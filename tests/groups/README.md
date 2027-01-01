# Test groups

Run bounded feature suites by their domain entrypoint instead of selecting a
broad test directory or invoking unrestricted discovery.

Examples:

```bash
python tools/run_bounded_tests.py --plan tests.groups.identity
python tools/run_bounded_tests.py --run tests.groups.identity

python tools/run_bounded_tests.py --plan tests.groups.reservations
python tools/run_bounded_tests.py --run tests.groups.reservations

python tools/run_bounded_tests.py --plan tests.groups.site_browser
python tools/run_bounded_tests.py --run tests.groups.site_browser

python tools/run_bounded_tests.py --plan tests.groups.site_content
python tools/run_bounded_tests.py --run tests.groups.site_content

python tools/run_bounded_tests.py --plan tests.groups.payments
python tools/run_bounded_tests.py --run tests.groups.payments

python tools/run_bounded_tests.py --plan tests.groups.cafe_operations
python tools/run_bounded_tests.py --run tests.groups.cafe_operations
```

Always use `--plan` first. The shared runner refuses any selection above 100
individual cases before starting a test. Groups are intentionally kept
non-overlapping so combining groups cannot execute the same test module twice.

The concrete modules remain at their existing `tests/test_*.py` paths for
compatibility with shared test fixtures, review probes and historical manual
workflows. New development and CI use these named group entrypoints. The
`beta_simulation` and `chr_integration` groups are opt-in and do not prove
real production, physical router or payment acceptance.
