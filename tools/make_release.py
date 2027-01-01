#!/usr/bin/env python3
"""Builds the release zip of the project without anything that must never travel with it: the development secret key
(data/.dev_secret_key), databases, .env files (except .env.example), key/certificate files (*.pem, *.key, *.p12,
*.pfx), caches, virtual environments and coverage files.

  python tools/make_release.py                      wifiyar-<version>.zip next to the project folder
  python tools/make_release.py --out /tmp/x.zip     choose the output file
  python tools/make_release.py --verify some.zip    only check a zip for forbidden files (exit 1 when it has any)

It only READS the project folder: it never deletes or changes a file there, so an existing installation keeps its
data/.dev_secret_key (the development MASTER_KEY is derived from it)."""
import argparse, fnmatch, os, re, stat, sys, zipfile

SKIP_DIRS = {"__pycache__", ".git", "venv", ".venv", "node_modules", ".pytest_cache", "data"}
SKIP_NAMES = {".env", ".dev_secret_key", ".ds_store"}
SKIP_PATTERNS = (
    "*.pyc", "*.pyo", "*.db", "*.db-wal", "*.db-shm", "*.sqlite", "*.sqlite3", ".coverage*", "*.swp", "*.log", "*.zip",
    "*.pem", "*.key", "*.p12", "*.pfx", ".env.*",
)
# the documented template is the one .env* file a release SHOULD carry
ALWAYS_OK_NAMES = {".env.example"}

def _forbidden_component(name, is_dir=False):
    """Check one path component; the environment template is allowed only as a file."""
    name = name.lower()
    if name in ALWAYS_OK_NAMES and not is_dir:
        return False
    return (
        (is_dir and name in SKIP_DIRS)
        or name in SKIP_NAMES
        or any(fnmatch.fnmatch(name, pat) for pat in SKIP_PATTERNS)
    )


def forbidden(path, is_dir=False):
    """True when a path or any sensitive directory component must not be in a release."""
    parts = re.split(r"[\\/]+", path.strip("/\\"))
    if any(_forbidden_component(part, is_dir=True) for part in parts[:-1]):
        return True
    return _forbidden_component(parts[-1], is_dir=is_dir)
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
            full_dir = os.path.join(base, d)
            rel_dir = os.path.normpath(os.path.join(rel_base, d))
            if os.path.islink(full_dir) or forbidden(rel_dir, is_dir=True):
                skipped.append(rel_dir + "/")
            else:
                keep.append(d)
        dirs[:] = keep
        for n in sorted(names):
            full = os.path.join(base, n)
            rel = os.path.normpath(os.path.join(rel_base, n))
            if os.path.abspath(full) == out_abs:
                continue
            try:
                mode = os.stat(full, follow_symlinks=False).st_mode
            except OSError:
                skipped.append(rel)
                continue
            if not stat.S_ISREG(mode):
                skipped.append(rel)
            elif forbidden(rel):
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
        bad = []
        seen = set()
        for info in z.infolist():
            name = info.filename
            portable = name.replace("\\", "/")
            parts = portable.rstrip("/").split("/")
            mode = (info.external_attr >> 16) & 0o170000
            unsafe_path = (
                portable.startswith("/")
                or bool(re.match(r"^[A-Za-z]:", portable))
                or any(part in ("", ".", "..") for part in parts)
            )
            collision = portable.casefold() in seen
            seen.add(portable.casefold())
            if info.is_dir():
                if (
                    unsafe_path
                    or collision
                    or mode not in (0, stat.S_IFDIR)
                    or forbidden(portable, is_dir=True)
                ):
                    bad.append(name)
                continue
            special_file = mode not in (0, stat.S_IFREG)
            if (
                unsafe_path
                or collision
                or special_file
                or forbidden(portable)
            ):
                bad.append(name)
        return bad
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
