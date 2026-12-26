"""R-107: the load tool drives many phones through the portal from one address and judges the result."""
import threading, unittest
from werkzeug.serving import make_server
from tests.support.web import WebEnv
from tools import load_test


class TestLoadTool(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.srv = make_server("127.0.0.1", 0, self.e.app, threaded=True)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.e.close()

    def test_phones_sharing_one_address_all_get_through_without_a_server_error(self):
        out = load_test.run(self.url, devices=12, rounds=1, router="r1", think=0)
        lines, code = load_test.judge(out)
        self.assertEqual(len(out["register"]), 12)
        self.assertTrue(all(s == 200 for s, _ in out["home"]), lines)
        failures = [
            (step, status)
            for step in load_test.STEPS
            for status, _ in out[step]
            if status >= 500 or status == 0
        ]
        self.assertEqual(failures, [], lines)
        self.assertEqual(code, 0, lines)   # the latency / 429 verdict of the tool must stay part of the check

    def test_it_refuses_to_run_without_the_test_server_flag(self):
        self.assertEqual(load_test.main([self.url]), 2)

    def test_a_server_error_or_a_slow_answer_fails_the_judgement(self):
        out = {s: [] for s in load_test.STEPS}
        out["home"] = [(200, 0.1)] * 19 + [(500, 0.1)]
        out["_seconds"] = 1
        self.assertEqual(load_test.judge(out)[1], 1)
        out["home"] = [(200, 3.0)] * 20
        self.assertEqual(load_test.judge(out)[1], 1)


if __name__ == "__main__":
    unittest.main()
