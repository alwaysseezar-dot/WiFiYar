"""The .env file: a line copied with its trailing comment must not stop the app from starting."""
import os, re, unittest
from wifiyar.config import Config

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def parse_like_load_env(text):
    out = {}
    for raw in text.splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            out[k.strip()] = re.sub(r"\s+#.*$", "", v).strip()
    return out

class TestEnvFile(unittest.TestCase):
    def test_trailing_comments_are_not_part_of_a_value(self):
        c = Config(env={"TOKEN_CODE_LENGTH": "8          # characters of a newly sold token",
            "SHIFT_WARN_HOURS": "12   # hours", "SHIFT_REQUIRED": "1   # yes",
                        "TOKEN_CODE_DIGITS_ONLY": "0     # no", "SHIFT_DIFF_TOLERANCE": "0 # x",
                        "TOKEN_GLOBAL_FAIL_MAX": "60  # per 10 min"})
        self.assertEqual(
            (
                c.TOKEN_CODE_LENGTH,
                c.SHIFT_WARN_HOURS,
                c.SHIFT_REQUIRED,
                c.TOKEN_CODE_DIGITS_ONLY,
                c.SHIFT_DIFF_TOLERANCE,
                c.TOKEN_GLOBAL_FAIL_MAX
            ),
            (8, 12, True, False, 0, 60)
        )
    def test_a_hash_without_a_space_before_it_stays_in_the_value(self):
        self.assertEqual(Config(env={"SECRET_KEY": "abc#def" + "x" * 40}).SECRET_KEY, "abc#def" + "x" * 40)
    def test_the_example_file_loads_and_has_no_inline_comments(self):
        text = open(os.path.join(ROOT, ".env.example"), encoding="utf-8").read()
        for raw in text.splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                self.assertNotRegex(line.partition("=")[2], r"\s#", f"inline comment: {line}")
        Config(env=parse_like_load_env(text))
    def test_load_env_script_strips_trailing_comments(self):
        ps = open(os.path.join(ROOT, "windows", "Load-Env.ps1"), encoding="utf-8").read()
        self.assertIn("-replace '\\s+#.*$', ''", ps)
        ps.encode("ascii")

if __name__ == "__main__":
    unittest.main()
