"""The installer must never expose application credentials before HTTPS is ready."""
import os
import shutil
import subprocess
import tempfile
import unittest


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALLER = os.path.join(ROOT, "deploy", "install-server.sh")


@unittest.skipUnless(shutil.which("bash"), "bash is required to exercise the Linux installer")
class InstallerHttpsTests(unittest.TestCase):
    def render(self, cert_ok, admin_access_mode="restricted"):
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        script = """
source "$INSTALLER"
PORTAL=portal.example.test
SITE=cafe.example.test
APP_DIR=/srv/wifiyar
NGINX_AVAIL="$TMP/available"
NGINX_ENABLED="$TMP/enabled"
SERVER_TUN_IP=10.99.0.1
ADMIN_ALLOW=
ADMIN_ACCESS_MODE=$ADMIN_ACCESS_MODE_VALUE
CERT_OK=$CERT_OK_VALUE
write_nginx
cat "$NGINX_AVAIL/wifiyar"
"""
        acme_root = os.path.join(temp, "acme")
        self.acme_root = acme_root
        env = dict(
            os.environ,
            INSTALLER=INSTALLER,
            TMP=temp,
            LE_WEBROOT=acme_root,
            CERT_OK_VALUE=str(cert_ok),
            ADMIN_ACCESS_MODE_VALUE=admin_access_mode,
        )
        result = subprocess.run(
            ["bash", "-c", script], cwd=ROOT, env=env, text=True, capture_output=True, check=True
        )
        return result.stdout

    def test_public_test_mode_opens_admin_and_staff_login_source_gate_only(self):
        rendered = self.render(1, "public-test")
        admin = rendered.split("location /admin {", 1)[1].split("\n  }", 1)[0]
        staff_login = rendered.split("location /api/v1/auth/ {", 1)[1].split("\n  }", 1)[0]
        for block in (admin, staff_login):
            self.assertNotIn("allow ", block)
            self.assertNotIn("deny all", block)
            self.assertIn("proxy_pass http://127.0.0.1:8000;", block)
            self.assertIn("TEST ONLY: source-IP restriction intentionally disabled", block)

    def test_restricted_mode_remains_default_and_blocks_untrusted_sources(self):
        rendered = self.render(1)
        admin = rendered.split("location /admin {", 1)[1].split("\n  }", 1)[0]
        staff_login = rendered.split("location /api/v1/auth/ {", 1)[1].split("\n  }", 1)[0]
        for block in (admin, staff_login):
            self.assertIn("allow 127.0.0.1;", block)
            self.assertIn("allow 10.99.0.0/24;", block)
            self.assertIn("deny all;", block)

    def test_invalid_admin_access_mode_is_rejected(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.render(1, "public")

    def test_admin_access_mode_is_persisted_and_can_be_restored(self):
        temp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp, True)
        env = dict(os.environ, INSTALLER=INSTALLER, TMP=temp)
        script = """
source "$INSTALLER"
ENV_FILE="$TMP/wifiyar.env"
printf 'SECRET_KEY=keep-me\\n' > "$ENV_FILE"
fix_env_perms() { :; }
ADMIN_ACCESS_MODE=public-test
load_admin_access_mode
grep -qx 'ADMIN_ACCESS_MODE=public-test' "$ENV_FILE"
ADMIN_ACCESS_MODE=restricted
load_admin_access_mode
grep -qx 'ADMIN_ACCESS_MODE=restricted' "$ENV_FILE"
grep -qx 'SECRET_KEY=keep-me' "$ENV_FILE"
"""
        result = subprocess.run(["bash", "-c", script], cwd=ROOT, env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_installer_shell_syntax_is_valid(self):
        result = subprocess.run(["bash", "-n", INSTALLER], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_acme_challenge_uses_resolved_webroot(self):
        for cert_ok in (0, 1):
            with self.subTest(cert_ok=cert_ok):
                rendered = self.render(cert_ok)
                self.assertIn(f"root {self.acme_root};", rendered)
                self.assertNotIn("root $ACME_ROOT;", rendered)

    def test_without_certificate_only_acme_challenge_is_open(self):
        rendered = self.render(0)
        self.assertIn("location ^~ /.well-known/acme-challenge/", rendered)
        self.assertIn("location / { return 503; }", rendered)
        self.assertNotIn("proxy_pass", rendered)
        self.assertNotIn("listen 443 ssl", rendered)
        self.assertNotIn("location /admin", rendered)

    def test_with_certificate_application_is_https_and_http_only_redirects(self):
        rendered = self.render(1)
        self.assertIn("listen 443 ssl;", rendered)
        self.assertIn("ssl_certificate /etc/letsencrypt/live/portal.example.test/fullchain.pem;", rendered)
        self.assertIn("location / { return 301 https://$host$request_uri; }", rendered)
        self.assertIn("proxy_pass http://127.0.0.1:8000;", rendered)
        self.assertIn("location /admin", rendered)
        http_block = rendered.split("server {", 2)[1]
        self.assertNotIn("proxy_pass", http_block)
