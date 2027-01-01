#!/usr/bin/env python3
"""Classify a complete PR file list for the safe documentation-only CI fast path.

Unknown, incomplete, duplicate, or malformed file lists always select the normal
validation path. This helper never decides which product tests are selected.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Iterable


def extract_changed_paths(payload: Any) -> list[str]:
    """Extract filenames from GitHub CLI --paginate --slurp output."""
    if not isinstance(payload, list):
        raise ValueError("GitHub changed-file response must be a JSON array.")

    if not payload:
        records: list[Any] = []
    elif all(isinstance(page, list) for page in payload):
        records = [record for page in payload for record in page]
    elif all(isinstance(record, dict) for record in payload):
        records = list(payload)
    else:
        raise ValueError("GitHub changed-file response has an unknown pagination shape.")

    paths: list[str] = []
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("GitHub changed-file response contains a malformed record.")
        filename = record.get("filename")
        if not isinstance(filename, str) or not filename.strip():
            raise ValueError("GitHub changed-file response is missing a filename.")
        paths.append(filename)
    return paths


def is_documentation_path(path: str) -> bool:
    """Only documentation files under docs/ and root-level Markdown qualify."""
    if not isinstance(path, str):
        return False
    normalized = path.replace("\\", "/")
    parts = normalized.split("/")
    if (
        not normalized
        or normalized.startswith("/")
        or "\\" in path
        or any(part in {".", ".."} for part in parts)
    ):
        return False
    if normalized.startswith("docs/"):
        return Path(normalized).suffix.lower() in {
            ".md", ".mdx", ".rst", ".txt", ".pdf", ".png", ".jpg",
            ".jpeg", ".gif", ".svg", ".webp",
        }
    return len(parts) == 1 and normalized.lower().endswith(".md")


def classify_changed_paths(
    changed_paths: Iterable[str], expected_count: int
) -> tuple[bool, str]:
    """Return (docs_only, explanation), failing closed on incomplete input."""
    paths = list(changed_paths)
    if expected_count < 1 or len(paths) != expected_count:
        return False, (
            f"incomplete changed-file list: received {len(paths)}, "
            f"expected {expected_count}; running the normal PR checks"
        )
    if not all(isinstance(path, str) and path for path in paths):
        return False, "malformed path in changed-file list; running the normal PR checks"
    if len(set(paths)) != len(paths):
        return False, "duplicate paths in changed-file list; running the normal PR checks"

    non_documentation = [path for path in paths if not is_documentation_path(path)]
    if non_documentation:
        return False, (
            "PR includes non-documentation paths; running the normal PR checks"
        )
    return True, "all changed paths are docs/** or root-level Markdown files"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files-json", required=True, type=Path)
    parser.add_argument("--expected-count", required=True, type=int)
    parser.add_argument("--github-output", required=True, type=Path)
    args = parser.parse_args()

    try:
        payload = json.loads(args.files_json.read_text(encoding="utf-8"))
        paths = extract_changed_paths(payload)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Unable to classify PR paths safely: {exc}", file=sys.stderr)
        return 2

    docs_only, reason = classify_changed_paths(paths, args.expected_count)
    with args.github_output.open("a", encoding="utf-8") as output:
        output.write(f"docs_only={str(docs_only).lower()}\n")
        output.write(f"scope_reason={reason}\n")
        output.write(f"scope_file_count={len(paths)}\n")

    print(f"Documentation-only: {str(docs_only).lower()}")
    print(f"Scope: {reason}")
    print(f"Changed files received: {len(paths)} / {args.expected_count}")
    for path in paths:
        print(f"  {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
