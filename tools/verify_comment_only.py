#!/usr/bin/env python3
"""Proves a change is comments/docstrings only: compares every .py file of two project trees by syntax tree,
with docstrings removed (comments never reach the tree). Any difference in behaviour-bearing code is reported.

  python tools/verify_comment_only.py /path/to/old/project            # old tree vs this project
Exit code 0 only if every old Python file still exists with an identical tree (new files are only listed)."""
import ast
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def stripped_dump(path):
    """AST dump of one file with every docstring removed (module, class and function level)."""
    tree = ast.parse(open(path, encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                node.body = body[1:]
    return ast.dump(tree, include_attributes=False)

def python_files(base):
    out = {}
    for top in ("wifiyar", "tests", "tools", "."):
        folder = os.path.join(base, top)
        names = os.listdir(folder) if top == "." else None
        if top == ".":
            for n in names:
                if n.endswith(".py"):
                    out[n] = os.path.join(folder, n)
            continue
        for dirpath, _dirs, files in os.walk(folder):
            if "__pycache__" in dirpath:
                continue
            for n in files:
                if n.endswith(".py"):
                    full = os.path.join(dirpath, n)
                    out[os.path.relpath(full, base)] = full
    return out

def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    old, new = python_files(sys.argv[1]), python_files(ROOT)
    bad = [f"removed: {n}" for n in sorted(set(old) - set(new))]
    added = sorted(set(new) - set(old))
    if added:
        print("new files (review them by eye):", ", ".join(added))
    for n in sorted(set(old) & set(new)):
        if stripped_dump(old[n]) != stripped_dump(new[n]):
            bad.append(f"code differs: {n}")
    print("\n".join(bad) if bad else f"OK: {len(new)} Python files identical apart from comments/docstrings")
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main())
