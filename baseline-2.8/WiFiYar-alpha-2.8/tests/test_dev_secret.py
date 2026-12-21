"""The development key file is created once even when several processes start at the same moment."""
import os, subprocess, sys, tempfile, time, unittest
from unittest import mock
from wifiyar.config import Config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
class TestDevSecret(unittest.TestCase):
    def test_losing_the_race_reads_the_winners_key_instead_of_crashing(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, "t.db")
            path = os.path.join(d, ".dev_secret_key")
            real = os.link
            def link(src, dst):
                # another process created it between our read and our create
                with open(dst, "w", encoding="utf-8") as f:
                    f.write("dev-the-winner")
                raise FileExistsError(dst)
            with mock.patch("os.link", link):
                key = Config(env={"DB_PATH": db}).SECRET_KEY
            self.assertEqual(key, "dev-the-winner")
            self.assertEqual(open(path).read(), "dev-the-winner")
            self.assertEqual(
                [f for f in os.listdir(d) if f.endswith(".tmp")], [], "no temp files left behind"
            )
    def test_the_key_file_is_private(self):
        with tempfile.TemporaryDirectory() as d:
            Config(env={"DB_PATH": os.path.join(d, "t.db")}).SECRET_KEY
            if os.name != "nt":
                self.assertEqual(oct(os.stat(os.path.join(d, ".dev_secret_key")).st_mode)[-3:], "600")
    def test_an_empty_file_from_a_process_that_is_still_writing_is_waited_for(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, "t.db")
            path = os.path.join(d, ".dev_secret_key")
            open(path, "w").close()
            reads = {"n": 0}
            real_open = open
            def fake_open(p, *a, **kw):
                if str(p) == path and (not a or a[0] == "r") and "w" not in str(kw.get("mode", "r")):
                    reads["n"] += 1
                    # the writer finishes on our 3rd look
                    if reads["n"] == 3:
                        real_open(path, "w", encoding="utf-8").write("dev-finished")
                return real_open(p, *a, **kw)
            with mock.patch("builtins.open", fake_open):
                key = Config(env={"DB_PATH": db}).SECRET_KEY
            self.assertEqual(key, "dev-finished")
    def test_eight_processes_starting_together_all_get_the_same_key(self):
        code = "import sys,time; from wifiyar.config import Config; t=float(sys.argv[2]); time.sleep(max(0, t-time.time())); print(Config(env={'DB_PATH': sys.argv[1]}).SECRET_KEY)"
        for round_ in range(3):
            with tempfile.TemporaryDirectory() as d:
                start = time.time() + 1.5
                procs = [
                    subprocess.Popen(
                        [sys.executable, "-c", code, os.path.join(d, "t.db"), str(start)],
                        cwd=ROOT,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        text=True
                    ) for _ in range(8)
                ]
                outs = [p.communicate(timeout=60) for p in procs]
                self.assertEqual([p.returncode for p in procs], [0] * 8, [o[1][-300:] for o in outs if o[1]])
                self.assertEqual(len({o[0].strip() for o in outs}), 1, "one shared key")
if __name__ == "__main__":
    unittest.main()
