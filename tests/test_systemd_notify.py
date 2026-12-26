"""systemd notification transport stays optional outside systemd."""
import socket
import tempfile
import unittest
from pathlib import Path

from wifiyar import systemd_notify


class SystemdNotifyTests(unittest.TestCase):
    def test_missing_notify_socket_is_a_safe_noop(self):
        self.assertFalse(systemd_notify.notify("WATCHDOG=1", environ={}))

    def test_sends_notification_to_filesystem_socket(self):
        with tempfile.TemporaryDirectory() as directory:
            address = str(Path(directory) / "notify.sock")
            server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            self.addCleanup(server.close)
            server.bind(address)
            self.assertTrue(systemd_notify.notify("WATCHDOG=1", {"NOTIFY_SOCKET": address}))
            self.assertEqual(server.recv(128), b"WATCHDOG=1")

    def test_supports_systemd_abstract_socket_addresses(self):
        address = "\\0wifiyar-test-notify"
        server = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.addCleanup(server.close)
        server.bind(address)
        self.assertTrue(systemd_notify.notify("READY=1", {"NOTIFY_SOCKET": "@wifiyar-test-notify"}))
        self.assertEqual(server.recv(128), b"READY=1")

    def test_unavailable_socket_does_not_crash_worker(self):
        self.assertFalse(
            systemd_notify.notify(
                "WATCHDOG=1",
                {"NOTIFY_SOCKET": "/tmp/wifiyar-notify-socket-that-does-not-exist"},
            )
        )


if __name__ == "__main__":
    unittest.main()
