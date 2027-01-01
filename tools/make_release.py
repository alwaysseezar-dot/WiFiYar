#!/usr/bin/env python3
"""Builds the release zip of the project without anything that must never travel with it: the development secret key
(data/.dev_secret_key), databases, .env files (except .env.example), key/certificate files (*.pem, *.key, *.p12,
*.pfx), caches, virtual environments and coverage files.

  python tools/make_release.py                      wifiyar-<version>.zip next to the project folder
  python tools/make_release.py --out /tmp/x.zip     choose the output file
  python tools/make_release.py --verify some.zip    only check a zip for forbidden files (exit 1 when it has any)

It only READS the project folder: it never deletes or changes a file there, so an existing installation keeps its
data/.dev_secret_key (the development MASTER_KEY is derived from it)."""
import argparse, fnmatch, os, re, sys, zipfile

SKIP_DIRS = {"__pycache__", ".git", "venv", ".venv", "node_modules", ".pytest_cache", "data"}
SKIP_NAMES = {".env", ".dev_secret_key", ".ds_store"}
SKIP_PATTERNS = (
    "*.pyc", "*.pyo", "*.db", "*.db-wal", "*.db-shm", "*.sqlite", "*.sqlite3", ".coverage*", "*.swp", "*.log", "*.zip",
    "*.pem", "*.key", "*.p12", "*.pfx", ".env.*",
)
# the documented template is the one .env* file a release SHOULD carry
ALWAYS_OK_NAMES = {".env.example"}

def forbidden(path):
    """True when a path (relative, with / or \\ separators) must not be in a release."""
    parts = re.split(r"[\\/]+", path.strip("/\\"))
    if any(p.lower() in SKIP_DIRS for p in parts[:-1]):
        return True
    name = parts[-1].lower()
    if name in ALWAYS_OK_NAMES:
        return False
    return name in SKIP_NAMES or any(fnmatch.fnmatch(name, pat) for pat in SKIP_PATTERNS)

def version_of(root):
    """The __version__ string of the project ('unknown' when it cannot be read)."""
    try:
        text = open(os.path.join(root, "wifiyar", "__init__.py"), encoding="utf-8").read()
    except OSError:
        return "unknown"
    m = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    return m.group(1) if m else "unknown"

def build(root, out_path, top=None):
    """Write the zip; every entry sits under `top` (default: the folder name). Returns (files, skipped paths)."""
    root, out_abs = os.path.abspath(root), os.path.abspath(out_path)
    top = top or os.path.basename(root)
    files, skipped = [], []
    for base, dirs, names in os.walk(root):
        rel_base = os.path.relpath(base, root)
        keep = []
        for d in sorted(dirs):
            if d.lower() in SKIP_DIRS:
                skipped.append(os.path.normpath(os.path.join(rel_base, d)) + "/")
            else:
                keep.append(d)
        dirs[:] = keep
        for n in sorted(names):
            full = os.path.join(base, n)
            rel = os.path.normpath(os.path.join(rel_base, n))
            if os.path.abspath(full) == out_abs:
                continue
            if forbidden(rel):
                skipped.append(rel)
            else:
                files.append((full, rel))
    with zipfile.ZipFile(out_abs, "w", zipfile.ZIP_DEFLATED) as z:
        for full, rel in files:
            z.write(full, f"{top}/{rel.replace(os.sep, '/')}")
    return [r for _, r in files], skipped

def verify(zip_path):
    """The entries of a zip that must not be in a release (empty list = clean)."""
    with zipfile.ZipFile(zip_path) as z:
        return [n for n in z.namelist() if not n.endswith("/") and forbidden(n.split("/", 1)[-1])]

def main():
    """Command line entry point."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--verify")
    a = ap.parse_args()
    if a.verify:
        bad = verify(a.verify)
        print("FORBIDDEN in zip:\n  " + "\n  ".join(bad) if bad else "clean: no forbidden file in the zip")
        sys.exit(1 if bad else 0)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = a.out or os.path.join(os.path.dirname(root), f"wifiyar-{version_of(root)}.zip")
    files, skipped = build(root, out)
    bad = verify(out)
    print(f"wrote {out}: {len(files)} files; left out {len(skipped)}: {', '.join(sorted(skipped)[:12])}")
    sys.exit(1 if bad else 0)

if __name__ == "__main__":
    main()
