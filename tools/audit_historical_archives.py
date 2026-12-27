"""Scan ZIP archives reachable in Git history for credential-shaped content.

The report deliberately records only archive/member paths and finding classes. Never print
matched values: the repository history may contain revoked or still-active credentials.
"""
import argparse
import io
import json
import re
import sqlite3
import subprocess
import zipfile
from pathlib import PurePosixPath

MAX_ARCHIVE_BYTES = 20 * 1024 * 1024
MAX_MEMBER_BYTES = 8 * 1024 * 1024
MAX_TOTAL_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_MEMBERS = 10000
KNOWN_DEV_KEY = ".dev_secret_key"

PATTERNS = (
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{30,}\b")),
    ("gitlab-token", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("telegram-bot-token", re.compile(r"\b[0-9]{6,}:[A-Za-z0-9_-]{25,}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{12,}\b")),
    ("url-credential", re.compile(r"://[^/\s:@]+:[^/@\s]{8,}@")),
)
ASSIGNMENT = re.compile(
    r"""(?im)^\s*(?:export\s+)?(?:SECRET_KEY|MASTER_KEY|ZARINPAL_MERCHANT_ID|TELEGRAM_TOKEN|ALERT_TELEGRAM_TOKEN|[A-Z0-9_]*(?:TOKEN|PASSWORD|API_KEY|PRIVATE_KEY))\s*[:=]\s*['"]?(?P<value>[A-Za-z0-9_./+=:-]{12,})"""
)
PLACEHOLDER_MARKERS = ("example", "placeholder", "change-me", "changeme", "your_", "xxxx", "$(")


def scan_text(text):
    """Return finding classes only; never return or log matching values."""
    findings = set()
    for name, pattern in PATTERNS:
        for match in pattern.finditer(text):
            if name == "url-credential":
                host_match = re.match(r"([^/:?#\s]+)", text[match.end():])
                if host_match:
                    host = host_match.group(1).lower().rstrip(".")
                    reserved_test_host = (
                        host in ("example", "test", "invalid", "localhost")
                        or host.endswith(
                            (
                                ".example",
                                ".test",
                                ".invalid",
                                ".localhost",
                                ".example.com",
                                ".example.net",
                                ".example.org",
                            )
                        )
                    )
                    if reserved_test_host:
                        continue
            findings.add(name)
    for match in ASSIGNMENT.finditer(text):
        value = match.group("value").lower()
        if not any(marker in value for marker in PLACEHOLDER_MARKERS):
            findings.add("credential-assignment-review")
    return sorted(findings)


def _scan_sqlite(payload):
    findings = set()
    connection = sqlite3.connect(":memory:")
    try:
        connection.deserialize(payload)
        tables = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        for (table,) in tables:
            quoted = '"' + table.replace('"', '""') + '"'
            cursor = connection.execute("SELECT * FROM " + quoted)
            for row_number, row in enumerate(cursor):
                if row_number >= 100000:
                    findings.add("database-row-scan-limit")
                    break
                for value in row:
                    if isinstance(value, str):
                        findings.update(scan_text(value[:100000]))
    except sqlite3.Error:
        findings.add("database-unreadable")
    finally:
        connection.close()
    return findings


def scan_archive_bytes(archive_name, payload):
    """Inspect one ZIP in memory and return redacted findings."""
    output = []
    if len(payload) > MAX_ARCHIVE_BYTES:
        return [{"archive": archive_name, "member": "", "kind": "archive-size-limit"}]
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except (OSError, zipfile.BadZipFile):
        return [{"archive": archive_name, "member": "", "kind": "invalid-zip"}]
    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_MEMBERS or sum(item.file_size for item in infos) > MAX_TOTAL_UNCOMPRESSED_BYTES:
            return [{"archive": archive_name, "member": "", "kind": "archive-expansion-limit"}]
        for info in infos:
            member = PurePosixPath(info.filename)
            if member.is_absolute() or ".." in member.parts or info.is_dir():
                continue
            kinds = set()
            if member.name == KNOWN_DEV_KEY:
                kinds.add("known-development-key-file")
            if info.flag_bits & 0x1:
                kinds.add("encrypted-member-unscanned")
            elif info.file_size <= MAX_MEMBER_BYTES:
                try:
                    data = archive.read(info)
                except (OSError, RuntimeError, zipfile.BadZipFile):
                    kinds.add("member-unreadable")
                    data = b""
                if data.startswith(b"SQLite format 3\x00"):
                    kinds.update(_scan_sqlite(data))
                elif data and b"\x00" not in data:
                    text = data.decode("utf-8", errors="replace")
                    if text and sum(ch.isprintable() or ch in "\r\n\t" for ch in text) / len(text) > 0.85:
                        kinds.update(scan_text(text))
            else:
                kinds.add("member-size-limit")
            for kind in sorted(kinds):
                output.append({"archive": archive_name, "member": info.filename, "kind": kind})
    return output


def historical_archives():
    objects = subprocess.run(
        ["git", "rev-list", "--objects", "--all"],
        check=True, capture_output=True, text=True
    ).stdout.splitlines()
    archives = {}
    for line in objects:
        parts = line.split(" ", 1)
        if len(parts) != 2 or not parts[1].lower().endswith(".zip"):
            continue
        sha, path = parts
        archives.setdefault(sha, set()).add(path)
    return archives


def audit_history():
    archives = historical_archives()
    findings = []
    scanned = 0
    for sha, paths in sorted(archives.items()):
        size = int(subprocess.run(
            ["git", "cat-file", "-s", sha], check=True, capture_output=True, text=True
        ).stdout.strip())
        if size > MAX_ARCHIVE_BYTES:
            findings.append({"archive": sorted(paths)[0], "member": "", "kind": "archive-size-limit"})
            continue
        payload = subprocess.run(
            ["git", "cat-file", "blob", sha], check=True, capture_output=True
        ).stdout
        scanned += 1
        for path in sorted(paths):
            findings.extend(scan_archive_bytes(path, payload))
    high_risk = [item for item in findings if item["kind"] not in (
        "known-development-key-file", "member-size-limit", "archive-size-limit",
        "credential-assignment-review"
    )]
    return {
        "archives_scanned": scanned,
        "findings": findings,
        "high_risk_count": len(high_risk),
        "review_candidate_count": sum(
            item["kind"] == "credential-assignment-review" for item in findings
        ),
        "known_development_key_count": sum(
            item["kind"] == "known-development-key-file" for item in findings
        ),
        "secret_values_included": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strict", action="store_true", help="fail when a non-baseline credential pattern is found"
    )
    parser.add_argument("--output", help="write the redacted JSON report to this path")
    args = parser.parse_args()
    report = audit_history()
    encoded = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as target:
            target.write(encoded + "\n")
    print(encoded)
    return 1 if args.strict and report["high_risk_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
