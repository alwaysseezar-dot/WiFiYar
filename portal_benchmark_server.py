"""WSGI entry point for the portal benchmark.

Each Gunicorn worker creates its own app against the same temporary test database.
The fake RouterOS server remains owned by the benchmark parent process.
"""
import json
import os

from wifiyar.web import create_app

config_path = os.environ.get("WIFIYAR_PORTAL_BENCHMARK_CONFIG")
if not config_path:
    raise RuntimeError("WIFIYAR_PORTAL_BENCHMARK_CONFIG is required")

with open(config_path, encoding="utf-8") as config_file:
    overrides = json.load(config_file)

app = create_app(overrides, env={})
