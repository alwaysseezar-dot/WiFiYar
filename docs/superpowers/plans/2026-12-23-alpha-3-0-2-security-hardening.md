# Alpha 3.0.2 Security Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver WiFiYar Alpha 3.0.2 with targeted security hardening and no application-flow regressions.

**Architecture:** Keep the existing Flask, router registry, and test-fixture boundaries. Enforce production RouterOS transport policy centrally in `wifiyar/routers.py`; keep development fixtures compatible. Narrow the redirect, logging, and temp-file changes to their existing call sites.

**Tech Stack:** Python 3.11+, Flask, SQLite, unittest, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-23-alpha-3-0-2-security-hardening-design.md`

## Global Constraints
- Work on `alpha-3.0.2`, based on `alpha-3.0.1`; never modify `main`.
- Do not add dependencies.
- Preserve RouterOS legacy MD5 challenge-response for RouterOS versions before 6.43.
- Keep plain TCP available only to non-production development/test configurations.
- Use GitHub Actions for repeatable test execution.

## Review Focus
- Existing router rows with `use_tls=0`: adapter construction must refuse them in production.
- TLS with verification disabled and no fingerprint: production must reject it.
- Pinned self-signed certificates: production must continue to permit them.
- Valid staff POSTs with a same-origin Referer: the route must redirect to its fixed internal destination.
- Overflow errors with control characters in the request path or exception message: the log record must not contain those attacker-controlled strings.

---

### Task 1: Regression tests

**Files:**
- Create: `tests/test_alpha_3_0_2_security.py`
- Modify: `tests/test_router_update.py`
- Modify: `tests/test_version.py`

- [ ] Write tests for production TLS policy: disabled TLS rejected at create, update and adapter construction; unverified TLS without a fingerprint rejected; pinned certificate accepted; development fake-router plain TCP remains permitted.
- [ ] Write request-level redirect tests for reservation action and customer kick using a same-origin Referer; assert the fixed internal redirect.
- [ ] Write overflow-log test with control characters; assert untrusted path and exception text are absent from log arguments.
- [ ] Run focused tests and verify the new policy tests fail for the expected reasons.
- [ ] Update the version regression to expect `alpha-3.0.2`.

### Task 2: Apply narrow fixes

**Files:**
- Modify: `wifiyar/routers.py`
- Modify: `wifiyar/web/admin_cafe.py`
- Modify: `wifiyar/web/admin_home.py`
- Modify: `wifiyar/web/__init__.py`
- Modify: `tools/review_probes.py`

- [ ] Add one central production-only router transport validator and call it from router creation, connection update, and adapter construction.
- [ ] Persist/validate the TLS verification setting on connection update; require CA verification or a non-empty pinned fingerprint in production.
- [ ] Replace both `request.referrer` redirects with their fixed internal `url_for` destinations.
- [ ] Remove request path and exception message from the overflow warning; retain request ID and exception class.
- [ ] Replace `tempfile.mktemp` with a `TemporaryDirectory`-scoped SQLite path and close the connection before directory cleanup.

### Task 3: Version, notes, and CI

**Files:**
- Modify: `wifiyar/__init__.py`
- Modify: `tests/test_version.py`
- Modify: `README.md`, `README_FA.md`, `STATUS.md`
- Create: `CHANGELOG_ALPHA_3_0_2_FA.md`
- Modify: `.github/workflows/alpha-3-branch-access.yml`, `.github/workflows/alpha-3-ci.yml`, `.github/workflows/codeql.yml`

- [ ] Set the project version to `alpha-3.0.2` and update user-facing version pointers.
- [ ] Record the exact security changes and validation status; do not claim a CI gate passed until the run is complete.
- [ ] Enable focused regression, full CI, and CodeQL workflows on `alpha-3.0.2`.

### Task 4: Verification

- [ ] Run focused tests first.
- [ ] Run the complete non-browser regression suite and static validation through GitHub Actions.
- [ ] Run CodeQL and inspect the new alerts; distinguish accepted legacy protocol findings from newly introduced issues.
- [ ] Verify branch head, changed files, and version metadata. Do not merge to `main` or tag a release without the owner's instruction.
