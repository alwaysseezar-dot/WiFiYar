"""The portal benchmark must reuse the Gunicorn command actually launched by the supervisor."""
import sys
import unittest

from tools.benchmark_portal import build_server_command


class PortalBenchmarkCommandTests(unittest.TestCase):
    """Keep local load tests aligned with the deployed Gunicorn settings."""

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
