"""The Gunicorn supervisor must never claim readiness before HTTP is live."""
import os
import sys
import unittest
from unittest import mock

import requests

from tests.support.web import WebEnv
from wifiyar import health
from tools.benchmark_portal import build_server_command

from wifiyar import web_supervisor


class WebSupervisorTests(unittest.TestCase):
    def test_default_bind_and_liveness_url_preserve_the_production_listener(self):
        with mock.patch.dict(os.environ, {"WIFIYAR_WEB_BIND": "127.0.0.1:8000"}):
            self.assertEqual(web_supervisor.web_bind(), "127.0.0.1:8000")
            self.assertEqual(web_supervisor.web_live_url(), "http://127.0.0.1:8000/live")
            self.assertEqual(web_supervisor.HEALTH_URL, "http://127.0.0.1:8000/live")

    def test_an_empty_optional_bind_uses_the_production_default(self):
        with mock.patch.dict(os.environ, {"WIFIYAR_WEB_BIND": ""}):
            self.assertEqual(web_supervisor.web_bind(), "127.0.0.1:8000")
            self.assertEqual(web_supervisor.web_live_url(), "http://127.0.0.1:8000/live")

    def test_custom_loopback_port_controls_gunicorn_and_liveness_probe(self):
        with mock.patch.dict(os.environ, {"WIFIYAR_WEB_BIND": "127.0.0.1:8001"}):
            command = web_supervisor.gunicorn_command()
            self.assertEqual(command[command.index("-b") + 1], "127.0.0.1:8001")
            self.assertEqual(web_supervisor.web_live_url(), "http://127.0.0.1:8001/live")

    def test_ipv6_loopback_bind_is_bracketed_for_gunicorn_and_probe(self):
        with mock.patch.dict(os.environ, {"WIFIYAR_WEB_BIND": "[::1]:8002"}):
            command = web_supervisor.gunicorn_command()
            self.assertEqual(command[command.index("-b") + 1], "[::1]:8002")
            self.assertEqual(web_supervisor.web_live_url(), "http://[::1]:8002/live")

    def test_non_loopback_or_malformed_bind_is_rejected(self):
        for value in (
            "0.0.0.0:8001",
            "192.168.1.10:8001",
            "127.0.0.1",
            "127.0.0.1:0",
            "127.0.0.1:65536",
            "127.0.0.1:8001/path",
            "localhost:8001",
        ):
            with self.subTest(value=value), mock.patch.dict(os.environ, {"WIFIYAR_WEB_BIND": value}):
                with self.assertRaises(ValueError):
                    web_supervisor.web_bind()

    def test_liveness_requires_http_200(self):
        with mock.patch.object(web_supervisor.requests, "get") as get:
            get.return_value.status_code = 200
            self.assertTrue(web_supervisor._is_live())
            get.assert_called_once_with(
                web_supervisor.HEALTH_URL,
                timeout=web_supervisor.PROBE_TIMEOUT_S,
                allow_redirects=False,
            )
            get.return_value.status_code = 503
            self.assertFalse(web_supervisor._is_live())

    def test_connection_errors_are_unhealthy_not_fatal(self):
        with mock.patch.object(
            web_supervisor.requests, "get", side_effect=requests.ConnectionError("offline")
        ):
            self.assertFalse(web_supervisor._is_live())

    def test_run_uses_the_selected_bind_for_both_gunicorn_and_its_probe(self):
        with mock.patch.dict(os.environ, {"WIFIYAR_WEB_BIND": "127.0.0.1:8003"}):
            child = mock.Mock()
            child.pid = 123
            child.poll.side_effect = [None, 7, 7]
            with mock.patch.object(web_supervisor.subprocess, "Popen", return_value=child) as popen:
                with mock.patch.object(web_supervisor, "_is_live", return_value=True) as probe:
                    with mock.patch.object(web_supervisor, "notify"):
                        with mock.patch.object(web_supervisor.time, "sleep"):
                            self.assertEqual(web_supervisor.run(), 7)
            command = popen.call_args.args[0]
            self.assertEqual(command[command.index("-b") + 1], "127.0.0.1:8003")
            probe.assert_called_once_with("http://127.0.0.1:8003/live")

    def test_gunicorn_exit_is_propagated_to_systemd(self):
        child = mock.Mock()
        child.poll.return_value = 7
        with mock.patch.object(web_supervisor.subprocess, "Popen", return_value=child):
            with mock.patch.object(web_supervisor, "notify") as notify:
                self.assertEqual(web_supervisor.run(), 7)
        notify.assert_not_called()

    def test_readiness_is_sent_only_after_liveness_succeeds(self):
        child = mock.Mock()
        child.poll.side_effect = [None, 0, 0]
        with mock.patch.object(web_supervisor.subprocess, "Popen", return_value=child):
            with mock.patch.object(web_supervisor, "_is_live", return_value=True):
                with mock.patch.object(web_supervisor, "notify") as notify:
                    self.assertEqual(web_supervisor.run(), 0)
        notify.assert_any_call("READY=1\nWATCHDOG=1\nSTATUS=WifiYar web/API ready")


class WebLivenessTests(unittest.TestCase):
    def setUp(self):
        self.env = WebEnv(gateway=False)
        self.client = self.env.client()
        self.addCleanup(self.env.close)

    def test_liveness_and_aggregate_health_diverge_when_only_worker_is_stale(self):
        normal = self.client.get("/live")
        self.assertEqual(normal.status_code, 200)
        self.assertEqual(normal.get_json(), {"status": "ok"})

        self.env.worker._progress("last_good_step")
        self.env.clock.advance(health.WORKER_STALE_MIN_S + 1)
        live = self.client.get("/live")
        aggregate = self.client.get("/health")

        self.assertEqual(live.status_code, 200, "liveness reflects the serving Flask/database stack")
        self.assertEqual(aggregate.status_code, 503, "aggregate health includes Worker state")
        self.assertEqual(aggregate.get_json(), {"status": "down"})

    def test_benchmark_changes_only_bind_and_wsgi_target(self):
        command = build_server_command(23456)

        self.assertEqual(command[:3], [sys.executable, "-m", "gunicorn"])
        self.assertEqual(command[command.index("-b") + 1], "127.0.0.1:23456")
        self.assertIn("portal_benchmark_server:app", command)
        self.assertNotIn("wsgi:app", command)

    def test_production_worker_and_timeout_settings_are_preserved(self):
        command = build_server_command(23456)

        self.assertEqual(command[command.index("-w") + 1], "3")
        self.assertEqual(command[command.index("--worker-class") + 1], "gthread")
        self.assertEqual(command[command.index("--threads") + 1], "8")
        self.assertEqual(command[command.index("--timeout") + 1], "60")


if __name__ == "__main__":
    unittest.main()
