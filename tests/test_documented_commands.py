"""R-106: a command written in the docs must do something (`python -m wifiyar.selftest` once ran nothing and exited 0)."""
import glob, os, re, unittest
from wifiyar import __version__

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestDocumentedCommands(unittest.TestCase):
    def test_every_python_dash_m_command_in_the_docs_has_a_main(self):
        seen = set()
        for f in glob.glob(os.path.join(ROOT, "docs", "*.md")) + glob.glob(os.path.join(ROOT, "*.md")):
            # a review file quotes the wrong commands it found, so it is a record, not an instruction
            if "REVIEW_" in os.path.basename(f) or "ADJUDICATION" in os.path.basename(f):
                continue
            with open(f, encoding="utf-8") as fh:
                seen.update(re.findall(r"python -m (wifiyar(?:\.\w+)*)(?![\w.])", fh.read()))
        self.assertTrue(seen)
        for mod in sorted(seen):
            base = os.path.join(ROOT, *mod.split("."))
            path = base + ".py" if os.path.isfile(base + ".py") else os.path.join(base, "__main__.py")
            with open(path, encoding="utf-8") as fh:
                self.assertIn("__main__", fh.read(), f"python -m {mod} would run nothing")


class VersionMetadata(unittest.TestCase):
    def test_project_version_is_alpha_7_2_0(self):
        self.assertEqual(__version__, "alpha-7.2.0")


if __name__ == "__main__":
    unittest.main()
