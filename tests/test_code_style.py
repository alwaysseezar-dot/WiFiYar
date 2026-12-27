"""The style rules of STYLE.md, enforced: line length, one statement per line, and a docstring on the long functions of
the layers people open first. Plus the two project tools (reflow, check_code) must have nothing to report."""
import ast
import collections
import glob
import io
import os
from pathlib import Path
import subprocess
import sys
import tokenize
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIMIT = 110
DOC_REQUIRED = (
    "wifiyar/web/api.py",
    "wifiyar/web/admin.py",
    "wifiyar/services/prepay.py",
    "wifiyar/services/pricing.py",
)

# Alpha 1.5: every function in the wifiyar package has a docstring; the test keeps it that way.
FULLY_DOCUMENTED = (
    "wifiyar/*.py",
    "wifiyar/*/*.py",
)

def python_files():
    out = []
    for top in ("wifiyar", "tests", "tools"):
        out += glob.glob(os.path.join(ROOT, top, "**", "*.py"), recursive=True)
    return sorted(f for f in out if "__pycache__" not in f)

def long_code_lines(path):
    """Lines over LIMIT whose length is NOT explained by one unbreakable string or comment."""
    src = Path(path).read_text(encoding="utf-8")
    lines = src.splitlines()
    biggest = collections.defaultdict(int)
    inner = set()
    fstring_starts = []
    # PEP 701 f-string tokens are exposed only by newer Python versions.
    fstring_start = getattr(tokenize, "FSTRING_START", None)
    fstring_end = getattr(tokenize, "FSTRING_END", None)
    for t in tokenize.generate_tokens(io.StringIO(src).readline):
        if t.type == tokenize.STRING:
            start, end = t.start, t.end
        elif fstring_start is not None and t.type == fstring_start:
            fstring_starts.append(t.start)
            continue
        elif fstring_end is not None and t.type == fstring_end:
            start, end = fstring_starts.pop(), t.end
        elif t.type == tokenize.COMMENT:
            biggest[t.start[0]] = max(biggest[t.start[0]], t.end[1] - t.start[1])
            continue
        else:
            continue
        if start[0] == end[0]:
            biggest[start[0]] = max(biggest[start[0]], end[1] - start[1])
        else:
            inner.update(range(start[0] + 1, end[0] + 1))
            biggest[start[0]] = max(biggest[start[0]], len(lines[start[0] - 1]) - start[1])
    return [
        i for i, line in enumerate(lines, 1)
        if len(line) > LIMIT and i not in inner and len(line) - biggest.get(i, 0) > LIMIT
    ]

def run_tool(*args):
    p = subprocess.run(
        [sys.executable, *args], cwd=ROOT, capture_output=True, text=True, timeout=300
    )
    return p.stdout + p.stderr

class TestStyle(unittest.TestCase):
    def test_no_code_line_is_longer_than_the_limit(self):
        bad = {os.path.relpath(f, ROOT): long_code_lines(f) for f in python_files()}
        bad = {f: ls for f, ls in bad.items() if ls}
        self.assertEqual(bad, {}, f"lines over {LIMIT} characters")

    def test_one_statement_per_line(self):
        bad = []
        for f in python_files():
            src = Path(f).read_text(encoding="utf-8")
            for t in tokenize.generate_tokens(io.StringIO(src).readline):
                if t.type == tokenize.OP and t.string == ";":
                    bad.append((os.path.relpath(f, ROOT), t.start[0]))
        self.assertEqual(bad, [], "';' joins two statements on one line")

    def test_long_functions_of_the_web_and_money_layers_have_a_docstring(self):
        missing = []
        for rel in DOC_REQUIRED:
            tree = ast.parse(Path(ROOT, rel).read_text(encoding="utf-8"))
            for f in ast.walk(tree):
                if (
                    isinstance(f, ast.FunctionDef)
                    and f.end_lineno - f.lineno + 1 >= 20
                    and not ast.get_docstring(f)
                ):
                    missing.append(f"{rel}:{f.lineno} {f.name}")
        self.assertEqual(missing, [], "write a one-line docstring")

    def test_the_documented_modules_keep_a_docstring_on_every_function_and_on_the_module(self):
        missing = []
        for pattern in FULLY_DOCUMENTED:
            for path in sorted(glob.glob(os.path.join(ROOT, pattern))):
                rel = os.path.relpath(path, ROOT)
                tree = ast.parse(Path(path).read_text(encoding="utf-8"))
                if not ast.get_docstring(tree):
                    missing.append(f"{rel}: module")
                for f in ast.walk(tree):
                    if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and not ast.get_docstring(f):
                        missing.append(f"{rel}:{f.lineno} {f.name}")
        self.assertEqual(missing, [], "write a one-line docstring (what it does, what it returns or refuses)")

    def test_every_package_of_wifiyar_explains_itself(self):
        missing = []
        for path in sorted(glob.glob(os.path.join(ROOT, "wifiyar", "**", "__init__.py"), recursive=True)):
            if not ast.get_docstring(ast.parse(Path(path).read_text(encoding="utf-8"))):
                missing.append(os.path.relpath(path, ROOT))
        self.assertEqual(missing, [], "a package needs a module docstring")

    def test_reflow_has_nothing_to_change(self):
        out = run_tool("tools/reflow.py", "--check")
        self.assertIn("0 file(s) would change; 0 problem(s)", out)

    def test_check_code_finds_nothing(self):
        out = run_tool("tools/check_code.py")
        self.assertIn("0 findings", out)
        self.assertIn("0 problems", out)

if __name__ == "__main__":
    unittest.main()
