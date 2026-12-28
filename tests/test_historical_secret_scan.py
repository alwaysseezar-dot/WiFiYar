"""Unit tests for the redacted historical archive credential scanner."""
import io
import json
import unittest
import zipfile

from tools.audit_historical_archives import scan_archive_bytes, scan_text


class HistoricalArchiveScanTests(unittest.TestCase):
    def test_development_secret_file_is_reported_without_revealing_value(self):
        value = "dev-" + "x" * 64
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("data/.dev_secret_key", value)
        findings = scan_archive_bytes("old.zip", archive.getvalue())
        report = json.dumps(findings)
        self.assertIn("known-development-key-file", report)
        self.assertNotIn(value, report)

    def test_credential_patterns_are_classified_without_values(self):
        fake = "123456:" + "A" * 30
        findings = scan_text("TELEGRAM_TOKEN=" + fake)
        report = json.dumps(findings)
        self.assertIn("telegram-bot-token", report)
        self.assertIn("credential-assignment-review", report)
        self.assertNotIn(fake, report)

    def test_reserved_example_host_credentials_are_not_treated_as_live_secrets(self):
        value = 'PAYMENT_URL="https://user:password@bank.example/start"'
        self.assertEqual(scan_text(value), [])

    def test_non_reserved_host_credentials_remain_flagged(self):
        value = 'PAYMENT_URL="https://user:password@bank.fake/start"'
        self.assertIn("url-credential", scan_text(value))

    def test_placeholder_environment_values_are_not_reported_as_credentials(self):
        self.assertEqual(scan_text("TELEGRAM_TOKEN=your_token_here"), [])


if __name__ == "__main__":
    unittest.main()
