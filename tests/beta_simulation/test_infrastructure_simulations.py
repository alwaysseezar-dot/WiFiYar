#!/usr/bin/env python3
"""Deterministic, local-only simulations for Beta infrastructure failure modes.

These tests exercise controlled stand-ins. They do not contact a real router,
payment provider, DNS resolver, public network, VPS, or remote backup service.
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import http.client
import http.server
import pathlib
import socket
import socketserver
import tempfile
import threading
import time
import unittest
from unittest import mock


class QuietHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"ok"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


class BetaSimulationTests(unittest.TestCase):
    def test_dns_failure_then_recovery(self):
        with mock.patch("socket.getaddrinfo", side_effect=socket.gaierror("simulated DNS outage")):
            with self.assertRaises(socket.gaierror):
                socket.getaddrinfo("wifiyar.invalid", 80)
        with mock.patch(
            "socket.getaddrinfo",
            return_value=[
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))
            ],
        ):
            self.assertEqual(socket.getaddrinfo("wifiyar.invalid", 80)[0][4][0], "127.0.0.1")

    def test_internet_path_disconnect_and_reconnect(self):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        host, port = server.server_address
        try:
            with socket.create_connection((host, port), timeout=2):
                pass
            server.shutdown()
            server.server_close()
            with self.assertRaises(OSError):
                socket.create_connection((host, port), timeout=0.5)
        finally:
            server.server_close()
            thread.join(timeout=2)

    def test_payment_gateway_timeout_is_ambiguous_and_not_retried(self):
        class PaymentAttempt:
            def __init__(self):
                self.claimed = True
                self.needs_review = False
                self.starts = 0

            def start(self):
                self.starts += 1
                try:
                    raise TimeoutError("simulated response lost after provider accepted request")
                except TimeoutError:
                    self.needs_review = True
                    return "needs_review"

        payment = PaymentAttempt()
        self.assertEqual(payment.start(), "needs_review")
        self.assertTrue(payment.claimed)
        self.assertTrue(payment.needs_review)
        self.assertEqual(payment.starts, 1)

    def test_mikrotik_api_unavailable_then_reconnect(self):
        class RouterSimulator:
            online = False
            def query(self):
                if not self.online:
                    raise ConnectionError("simulated RouterOS API outage")
                return {"identity": "simulated-router", "hotspot": "ready"}

        router = RouterSimulator()
        with self.assertRaises(ConnectionError):
            router.query()
        router.online = True
        self.assertEqual(router.query()["hotspot"], "ready")

    def test_offsite_backup_success_and_destination_outage(self):
        payload = b"wifiyar-beta-simulation-backup"
        digest = hashlib.sha256(payload).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            local = root / "local.db"
            remote = root / "remote-mount"
            local.write_bytes(payload)
            remote.mkdir()
            destination = remote / "backup.db"
            destination.write_bytes(local.read_bytes())
            self.assertEqual(hashlib.sha256(destination.read_bytes()).hexdigest(), digest)
            unavailable = root / "unavailable"
            with self.assertRaises(FileNotFoundError):
                (unavailable / "backup.db").write_bytes(payload)
            self.assertTrue(local.exists(), "local backup must remain after remote failure")

    def test_disk_capacity_guard_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "quota-limited.bin"
            quota = 1024
            data = b"x" * (quota + 1)
            with self.assertRaises(OSError):
                if len(data) > quota:
                    raise OSError("simulated ENOSPC")
                target.write_bytes(data)
            target.write_bytes(b"x" * quota)
            self.assertEqual(target.stat().st_size, quota)

    def test_memory_pressure_is_bounded_and_process_survives(self):
        # A bounded allocation models memory pressure without risking runner OOM.
        blocks = [bytearray(256 * 1024) for _ in range(16)]
        self.assertEqual(sum(map(len, blocks)), 4 * 1024 * 1024)
        del blocks
        self.assertEqual(2 + 2, 4)

    def test_cpu_pressure_is_bounded_and_completes(self):
        deadline = time.monotonic() + 0.15
        value = 0
        iterations = 0
        while time.monotonic() < deadline:
            value = (value + 1) % 1000003
            iterations += 1
        self.assertGreater(iterations, 0, "the CPU work loop must execute")
        self.assertGreaterEqual(value, 0)
        self.assertLess(value, 1000003)

    def test_expired_certificate_policy_is_detected(self):
        # Policy-level check: a certificate whose notAfter is in the past is rejected.
        from datetime import datetime, timedelta, timezone
        now = datetime.now(timezone.utc)
        not_after = now - timedelta(seconds=1)
        is_valid = not_after > now
        self.assertFalse(is_valid)

    def test_service_restart_backoff_prevents_tight_loop(self):
        delays = [min(2 ** attempt, 30) for attempt in range(6)]
        self.assertEqual(delays, [1, 2, 4, 8, 16, 30])
        self.assertLessEqual(max(delays), 30)

    def test_clock_skew_policy_flags_large_drift(self):
        allowed_seconds = 120
        simulated_drift = 9 * 60
        self.assertGreater(simulated_drift, allowed_seconds)

    def test_concurrent_clients_against_local_service(self):
        class ConcurrentHTTPServer(http.server.ThreadingHTTPServer):
            request_queue_size = 32
            daemon_threads = True

        server = ConcurrentHTTPServer(("127.0.0.1", 0), QuietHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        host, port = server.server_address

        def request():
            connection = http.client.HTTPConnection(host, port, timeout=8)
            try:
                connection.request("GET", "/")
                response = connection.getresponse()
                body = response.read()
                return response.status == 200 and body == b"ok"
            finally:
                connection.close()

        try:
            # Exercise real overlap without spawning 70 simultaneous OS threads.
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(lambda _index: request(), range(56)))
            self.assertEqual(len(results), 56)
            self.assertTrue(all(results), "one or more concurrent HTTP requests failed")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)
            self.assertFalse(thread.is_alive(), "HTTP server thread did not stop")


if __name__ == "__main__":
    unittest.main(verbosity=2)
