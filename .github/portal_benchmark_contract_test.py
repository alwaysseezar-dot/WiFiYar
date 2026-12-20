"""Contract test: the portal load benchmark must mirror the production Gunicorn service."""
import shlex
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.benchmark_portal import build_server_command


class TestPortalBenchmarkServerContract(unittest.TestCase):
    def test_benchmark_reuses_the_production_gunicorn_options(self):
        service = (ROOT / "deploy" / "wifiyar-web.service").read_text(encoding="utf-8")
        exec_line = next(line for line in service.splitlines() if line.startswith("ExecStart="))
        production = shlex.split(exec_line.partition("=")[2])
        self.assertTrue(production[0].endswith("/gunicorn"))

        port = 23456
        expected = []
        for arg in production[1:]:
            if arg == "127.0.0.1:8000":
                expected.append(f"127.0.0.1:{port}")
            elif arg == "wsgi:app":
                expected.append("portal_benchmark_server:app")
            else:
                expected.append(arg)

        self.assertEqual(
            build_server_command(port),
            [sys.executable, "-m", "gunicorn", *expected],
        )


if __name__ == "__main__":
    unittest.main()
