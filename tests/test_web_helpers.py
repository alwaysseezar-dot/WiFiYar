"""Shared web helper regression tests."""
import unittest
from types import SimpleNamespace

from wifiyar.web.helpers import branch_scope, gateway_origin


class GatewayOriginTests(unittest.TestCase):
    """Validate the payment form-action origin independently from route rendering."""

    def origin(self, value):
        """Build a minimal config and return the shared helper result."""
        return gateway_origin(SimpleNamespace(ZARINPAL_STARTPAY_BASE=value))

    def test_branch_scope_keeps_branch_id_and_global_none(self):
        self.assertEqual(branch_scope({"branch_id": 12}), 12)
        self.assertIsNone(branch_scope({"branch_id": None}))

    def test_https_origin_keeps_non_default_port_and_discards_path(self):
        self.assertEqual(
            self.origin("https://Pay.Example:8443/pg/StartPay?x=1"),
            "https://pay.example:8443",
        )

    def test_http_origin_is_supported_for_configured_sandbox(self):
        self.assertEqual(
            self.origin("http://sandbox.example.test:8080/start"),
            "http://sandbox.example.test:8080",
        )

    def test_idna_host_is_normalized_to_ascii(self):
        self.assertEqual(
            self.origin("https://مثال.إختبار/payment"),
            "https://xn--mgbh0fb.xn--kgbechtv",
        )

    def test_invalid_or_credential_bearing_targets_are_rejected(self):
        for value in (
            "",
            None,
            "/relative/path",
            "javascript:alert(1)",
            "file:///tmp/payment",
            "https:///missing-host",
            "https://user:password@bank.example/start",
            "https://bank.example:70000/start",
            "https://bank.example:0/start",
            "https://[broken-ipv6/start",
        ):
            with self.subTest(value=value):
                self.assertEqual(self.origin(value), "")


if __name__ == "__main__":
    unittest.main()
