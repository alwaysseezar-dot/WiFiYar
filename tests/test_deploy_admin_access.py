"""Rendered Nginx staff-access policy tests for the production installer."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "deploy" / "install-server.sh"


class TestGeneratedNginxAdminAccess(unittest.TestCase):
    def render(self, mode, admin_allow=""):
        with tempfile.TemporaryDirectory() as directory:
            temp = Path(directory)
            available = temp / "sites-available"
            enabled = temp / "sites-enabled"
            env = os.environ.copy()
            env.update({
                "ADMIN_ACCESS_MODE": mode,
                "ADMIN_ALLOW": admin_allow,
                "SERVER_TUN_IP": "10.99.0.1",
                "PORTAL_DOMAIN": "portal.example.test",
                "SITE_DOMAIN": "",
                "APP_DIR": "/opt/wifiyar",
                "NGINX_AVAIL": str(available),
                "NGINX_ENABLED": str(enabled),
            })
            result = subprocess.run(
                ["bash", "-c", 'source "$1" && write_nginx', "wifiyar-test", str(INSTALLER)],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            generated = available / "wifiyar"
            rendered = generated.read_text(encoding="utf-8")
            nginx = shutil.which("nginx")
            if nginx:
                # Make the rendered site file self-contained for an unprivileged syntax check.
                rendered = rendered.replace(
                    "/var/log/nginx/wifiyar.access.log",
                    str(temp / "wifiyar.access.log")
                ).replace("listen 80;", "listen 18080;")
                generated.write_text(rendered, encoding="utf-8")
                config = temp / "nginx.conf"
                config.write_text(
                    "pid " + str(temp / "nginx.pid") + ";\nerror_log "
                    + str(temp / "nginx.error.log") + ";\nevents {}\nhttp {\n  include "
                    + str(generated) + ";\n}\n",
                    encoding="utf-8",
                )
                parsed = subprocess.run(
                    [nginx, "-t", "-c", str(config), "-p", str(temp)],
                    text=True,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(parsed.returncode, 0, parsed.stdout + parsed.stderr)
            return rendered

    def test_default_allowlist_mode_restricts_all_staff_routes(self):
        rendered = self.render("allowlist", "203.0.113.7")
        self.assertIn("location = /admin/login", rendered)
        self.assertIn("location /admin", rendered)
        self.assertIn("location = /api/v1/auth/login", rendered)
        self.assertIn("location /api/v1/auth/", rendered)
        self.assertIn("allow 127.0.0.1;", rendered)
        self.assertIn("allow 10.99.0.0/24;", rendered)
        self.assertIn("allow 203.0.113.7;", rendered)
        self.assertIn("deny all;", rendered)

    def test_public_mode_opens_only_staff_routes_without_an_ip_allowlist(self):
        rendered = self.render("public")
        self.assertIn("location = /admin/login", rendered)
        self.assertIn("location /admin", rendered)
        self.assertIn("location = /api/v1/auth/login", rendered)
        self.assertIn("location /api/v1/auth/", rendered)
        self.assertNotIn("deny all;", rendered)
        self.assertNotIn("allow 127.0.0.1;", rendered)
        self.assertIn("limit_req zone=wifiyar_staff_login burst=30 nodelay;", rendered)
        self.assertIn("limit_req_status 429;", rendered)
        self.assertIn("limit_req_zone $binary_remote_addr zone=wifiyar_staff_login:10m rate=60r/m;", rendered)

    def test_installer_shell_syntax_is_valid(self):
        result = subprocess.run(
            ["bash", "-n", str(INSTALLER)],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
