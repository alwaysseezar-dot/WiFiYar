"""Opt-in integration test against a disposable MikroTik CHR running in QEMU.

The ordinary CI suite skips this class. The dedicated CHR workflow explicitly sets
WIFIYAR_CHR_TEST_APPROVED=YES and connects to loopback-forwarded API-SSL with a pinned SHA-256 certificate.
"""
import os
import re
import secrets
import unittest
import uuid

from wifiyar.routeros.adapter import RouterOSAdapter


def _chr_enabled():
    return os.environ.get("WIFIYAR_CHR_TEST_APPROVED") == "YES"


@unittest.skipUnless(_chr_enabled(), "requires the dedicated disposable CHR workflow")
class TestRouterOSCHRAdapter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        required = (
            "WIFIYAR_CHR_HOST",
            "WIFIYAR_CHR_PORT",
            "WIFIYAR_CHR_USERNAME",
            "WIFIYAR_CHR_PASSWORD",
            "WIFIYAR_CHR_EXPECTED_VERSION",
            "WIFIYAR_CHR_TLS_FINGERPRINT",
        )
        missing = [name for name in required if not os.environ.get(name)]
        if missing:
            raise RuntimeError("Missing CHR integration settings: " + ", ".join(missing))

        cls.host = os.environ["WIFIYAR_CHR_HOST"]
        cls.port = int(os.environ["WIFIYAR_CHR_PORT"])
        cls.expected_version = os.environ["WIFIYAR_CHR_EXPECTED_VERSION"]
        cls.hotspot_server = os.environ.get("WIFIYAR_CHR_HOTSPOT_SERVER", "all")
        use_tls = os.environ.get("WIFIYAR_CHR_USE_TLS", "false").lower() in {
            "1", "true", "yes"
        }

        # The disposable guest is reachable only through QEMU's loopback host-forward,
        # and its API credentials must still be protected by API-SSL with a certificate pin.
        if cls.host not in {"127.0.0.1", "::1", "localhost"}:
            raise RuntimeError("CHR API-SSL credentials are permitted only on loopback")
        if not use_tls:
            raise RuntimeError("CHR integration requires TLS; plaintext RouterOS API is not accepted")
        fingerprint = os.environ.get("WIFIYAR_CHR_TLS_FINGERPRINT")
        if not fingerprint:
            raise RuntimeError("TLS CHR runs require a pinned certificate fingerprint")
        if fingerprint and not re.fullmatch(r"[0-9a-fA-F:]{64,95}", fingerprint):
            raise RuntimeError("Invalid CHR TLS fingerprint format")

        cls.adapter = RouterOSAdapter(
            host=cls.host,
            port=cls.port,
            username=os.environ["WIFIYAR_CHR_USERNAME"],
            password=os.environ["WIFIYAR_CHR_PASSWORD"],
            use_tls=use_tls,
            timeout=10.0,
            tls_fingerprint=fingerprint,
            tls_verify=not bool(fingerprint),
            hotspot_server=cls.hotspot_server,
        )
        try:
            resource = cls.adapter.system_resource()
            if "CHR" not in str(resource.get("board", "")).upper():
                raise RuntimeError(
                    "Refusing mutations: RouterOS board-name does not identify a CHR"
                )
            actual_version = str(resource.get("version", "")).split()[0]
            if actual_version != cls.expected_version:
                raise RuntimeError(
                    f"CHR version mismatch: expected {cls.expected_version}, "
                    f"received {actual_version or 'unknown'}"
                )
            # Exercise the HotSpot menu before any mutation. A list is valid even
            # when no HotSpot server is provisioned in this first-stage test.
            servers = cls.adapter.hotspot_servers()
            if not isinstance(servers, list):
                raise RuntimeError("Unexpected RouterOS HotSpot response")
        except Exception:
            cls.adapter.close()
            raise

        cls.prefix = "wyci-" + uuid.uuid4().hex[:12] + "-"
        cls.profile = cls.prefix + "profile"
        cls.user = cls.prefix + "user"

    @classmethod
    def tearDownClass(cls):
        adapter = getattr(cls, "adapter", None)
        if adapter:
            adapter.close()

    def test_profile_and_hotspot_user_lifecycle(self):
        adapter = self.adapter
        password = secrets.token_urlsafe(24)
        try:
            self.assertEqual(
                adapter.ensure_profile(self.profile, down_kbps=512, up_kbps=256, shared_users=2),
                "created",
            )
            self.assertEqual(
                adapter.ensure_profile(self.profile, down_kbps=512, up_kbps=256, shared_users=2),
                "cached",
            )
            self.assertEqual(
                adapter.ensure_profile(self.profile, down_kbps=768, up_kbps=384, shared_users=2),
                "updated",
            )

            created = adapter.upsert_user(
                name=self.user,
                profile=self.profile,
                limit_uptime_s=3600,
                limit_bytes_total=1_048_576,
                disabled=False,
                password=password,
                comment="WiFiYar disposable CHR integration test",
            )
            self.assertTrue(created)

            row = adapter.get_user(self.user)
            self.assertIsNotNone(row)
            self.assertEqual(row["profile"], self.profile)
            self.assertFalse(row["disabled"])
            self.assertEqual(row["limit_uptime_s"], 3600)
            self.assertEqual(row["limit_bytes_total"], 1_048_576)
            self.assertIn(self.user, adapter.list_users(self.prefix))

            updated = adapter.upsert_user(
                name=self.user,
                profile=self.profile,
                limit_uptime_s=1800,
                limit_bytes_total=524_288,
                disabled=True,
            )
            self.assertFalse(updated)
            row = adapter.get_user(self.user)
            self.assertTrue(row["disabled"])
            self.assertEqual(row["limit_uptime_s"], 1800)
            self.assertEqual(row["limit_bytes_total"], 524_288)

            self.assertTrue(adapter.remove_user(self.user))
            self.assertIsNone(adapter.get_user(self.user))
        finally:
            # Remove only this run's unique test objects. Cleanup errors should not
            # hide the original assertion/connection failure.
            try:
                adapter.remove_user(self.user)
            except Exception:
                pass
            try:
                adapter.remove_profile(self.profile)
            except Exception:
                pass


if __name__ == "__main__":
    unittest.main()
