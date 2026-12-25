"""Protocol input bounds, prefix validation and absolute timeout regressions."""
import socket
import threading
import time
import unittest

from wifiyar.routeros.api import (
    MAX_COMMAND_BYTES,
    MAX_WORD_BYTES,
    RouterOSClient,
    RouterOSConnectionError,
    encode_length,
    encode_sentence,
)


class TestRouterOSLimits(unittest.TestCase):
    def client_pair(self, timeout=1.0):
        left, right = socket.socketpair()
        client = RouterOSClient("localhost", 8729, "u", "p", use_tls=False, timeout=timeout)
        client.sock = left
        self.addCleanup(left.close)
        self.addCleanup(right.close)
        return client, right

    def test_encode_length_checks_uint32_bounds(self):
        self.assertEqual(encode_length(0), b"\x00")
        self.assertEqual(encode_length(0xFFFFFFFF), b"\xf0\xff\xff\xff\xff")
        for value in (-1, 0x100000000, True, 1.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                encode_length(value)

    def test_only_f0_is_five_byte_prefix_marker(self):
        for prefix in range(0xF1, 0x100):
            client, peer = self.client_pair()
            peer.sendall(bytes([prefix]))
            with self.subTest(prefix=prefix), self.assertRaises(RouterOSConnectionError):
                client._read_length()
        client, peer = self.client_pair()
        peer.sendall(b"\xf0\x00\x00\x00\x01")
        self.assertEqual(client._read_length(), 1)

    def test_oversized_announced_word_is_rejected_before_body_read(self):
        client, peer = self.client_pair()
        peer.sendall(encode_length(MAX_WORD_BYTES + 1))
        with self.assertRaisesRegex(RouterOSConnectionError, "exceeds maximum size"):
            client._read_sentence(time.monotonic() + 1, {"bytes": 0, "words": 0, "sentences": 0})

    def test_fragmented_sentence_is_reassembled(self):
        client, peer = self.client_pair()
        frame = encode_sentence(["!re", "=name=hotspot", "=uptime=00:00:01"])
        def writer():
            for byte in frame:
                peer.send(bytes([byte]))
                time.sleep(0.001)
        thread = threading.Thread(target=writer)
        thread.start()
        result = client._read_sentence(time.monotonic() + 1, {"bytes": 0, "words": 0, "sentences": 0})
        thread.join()
        self.assertEqual(result, ["!re", "=name=hotspot", "=uptime=00:00:01"])

    def test_slow_drip_cannot_reset_absolute_deadline(self):
        client, peer = self.client_pair(timeout=0.5)
        def writer():
            try:
                for byte in b"abcd":
                    time.sleep(0.08)
                    peer.send(bytes([byte]))
            except OSError:
                pass
        thread = threading.Thread(target=writer)
        thread.start()
        started = time.monotonic()
        with self.assertRaisesRegex(RouterOSConnectionError, "deadline"):
            client._read_exact(4, deadline=started + 0.13)
        elapsed = time.monotonic() - started
        thread.join(timeout=0.5)
        self.assertLess(elapsed, 0.30)


    def test_outbound_sentences_are_bounded_before_allocation(self):
        from wifiyar.routeros import api
        with self.assertRaisesRegex(ValueError, "outbound word"):
            encode_sentence(["x" * (MAX_WORD_BYTES + 1)])
        with self.assertRaisesRegex(ValueError, "word count"):
            encode_sentence(["x"] * (api.MAX_SENTENCE_WORDS + 1))
        with self.assertRaisesRegex(ValueError, "sentence exceeds"):
            encode_sentence(["x" * (api.MAX_WORD_BYTES - 1)] * 17)

    def test_command_response_byte_budget_is_enforced(self):
        client, peer = self.client_pair()
        peer.sendall(b"\x01")
        with self.assertRaisesRegex(RouterOSConnectionError, "byte limit"):
            client._read_exact(
                1, time.monotonic() + 1, {"bytes": MAX_COMMAND_BYTES, "words": 0, "sentences": 0}
            )

    def test_sentence_word_count_is_bounded(self):
        from wifiyar.routeros import api
        client, peer = self.client_pair()
        frame = b"".join(encode_length(1) + b"x" for _ in range(api.MAX_SENTENCE_WORDS + 1))
        peer.sendall(frame)
        with self.assertRaisesRegex(RouterOSConnectionError, "word count"):
            client._read_sentence(time.monotonic() + 1, {"bytes": 0, "words": 0, "sentences": 0})


if __name__ == "__main__":
    unittest.main()
