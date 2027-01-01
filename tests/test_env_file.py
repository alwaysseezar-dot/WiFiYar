"""The .env file: a line copied with its trailing comment must not stop the app from starting."""
import os, re, unittest
from wifiyar.config import Config, SECRET_ENV_KEYS
from wifiyar import secrets_store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def parse_like_load_env(text):
    out = {}
    for raw in text.splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            k, _, v = line.partition("=")
            key = k.strip()
            out[key] = v.strip() if key in SECRET_ENV_KEYS else re.sub(r"\s+#.*$", "", v).strip()
    return out

class TestEnvFile(unittest.TestCase):
    def test_trailing_comments_are_not_part_of_a_value(self):
        c = Config(env={"TOKEN_CODE_LENGTH": "8          # characters of a newly sold token",
            "SHIFT_WARN_HOURS": "12   # hours", "SHIFT_REQUIRED": "1   # yes",
                        "TOKEN_CODE_DIGITS_ONLY": "0     # no", "SHIFT_DIFF_TOLERANCE": "0 # x",
                        "TOKEN_GLOBAL_FAIL_MAX": "60  # per 10 min"})
        self.assertEqual(
            (
                c.TOKEN_CODE_LENGTH,
                c.SHIFT_WARN_HOURS,
                c.SHIFT_REQUIRED,
                c.TOKEN_CODE_DIGITS_ONLY,
                c.SHIFT_DIFF_TOLERANCE,
                c.TOKEN_GLOBAL_FAIL_MAX
            ),
            (8, 12, True, False, 0, 60)
        )
    # a genuine (all-zero) Fernet key: Config now validates MASTER_KEY format at boot
    FERNET_KEY = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="

    def test_production_rejects_explicitly_disabled_secure_cookie(self):
        with self.assertRaisesRegex(RuntimeError, "COOKIE_SECURE"):
            Config(env={"APP_ENV": "production", "SECRET_KEY": "s" * 48,
                        "MASTER_KEY": self.FERNET_KEY, "COOKIE_SECURE": "0"})

    def test_production_cookie_secure_defaults_on_and_development_can_disable(self):
        prod = Config(env={"APP_ENV": "production", "SECRET_KEY": "s" * 48,
                          "MASTER_KEY": self.FERNET_KEY})
        dev = Config(env={"APP_ENV": "development", "COOKIE_SECURE": "0"})
        self.assertTrue(prod.COOKIE_SECURE)
        self.assertFalse(dev.COOKIE_SECURE)

    def test_private_webhook_allowlist_is_parsed_and_digits_only_warns(self):
        with self.assertLogs("wifiyar.config", level="WARNING"):
            c = Config(env={
                "WEBHOOK_PRIVATE_ALLOWLIST": "192.168.88.10,accounting.lan,10.20.0.0/24",
                "TOKEN_CODE_DIGITS_ONLY": "1",
                "TOKEN_GLOBAL_FAIL_ACTION": "warn"
            })
        self.assertEqual(c.WEBHOOK_PRIVATE_ALLOWLIST, ["192.168.88.10", "accounting.lan", "10.20.0.0/24"])

    def test_a_hash_without_a_space_before_it_stays_in_the_value(self):
        self.assertEqual(Config(env={"SECRET_KEY": "abc#def" + "x" * 40}).SECRET_KEY, "abc#def" + "x" * 40)
    def test_a_secret_containing_space_hash_is_not_truncated(self):
        # regression: g() used to strip ' #...' from EVERY value, silently truncating a secret
        # that legitimately contains ' #' (verified: 'abcd #1234efgh' became 'abcd')
        secret = "abcd #1234efgh" + "x" * 32
        self.assertEqual(Config(env={"SECRET_KEY": secret}).SECRET_KEY, secret)
        # ...while accidental OUTER whitespace is still trimmed, as before this change
        self.assertEqual(Config(env={"SECRET_KEY": "  " + secret + "  "}).SECRET_KEY, secret)
    def test_fixed_format_identifiers_keep_comment_stripping(self):
        # merchant ids / bot tokens have fixed charsets that can never contain ' #', so their
        # lines keep the historic comment stripping (only free-form secrets are exempt)
        c = Config(env={
            "ZARINPAL_MERCHANT_ID": "12345678-1234-1234-1234-123456789012  # live",
            "TELEGRAM_TOKEN": "123456:ABC-DEF  # the bot",
        })
        self.assertEqual(c.ZARINPAL_MERCHANT_ID, "12345678-1234-1234-1234-123456789012")
        self.assertEqual(c.TELEGRAM_TOKEN, "123456:ABC-DEF")
    def test_a_master_key_with_lost_padding_is_accepted(self):
        # The boot check accepts missing base64 padding and stores the canonical padded form.
        cfg = Config(env={"MASTER_KEY": self.FERNET_KEY.rstrip("=")})
        plaintext = "a real encrypted secret round-trip"
        ciphertext = secrets_store.encrypt(cfg.MASTER_KEY, plaintext)
        self.assertEqual(secrets_store.resolve(cfg.MASTER_KEY, ciphertext), plaintext)
    def test_malformed_master_key_fails_at_boot_instead_of_at_first_use(self):
        with self.assertRaisesRegex(RuntimeError, "MASTER_KEY"):
            Config(env={"MASTER_KEY": "not-a-fernet-key"})
    def test_master_key_with_a_pasted_comment_fails_loudly_not_silently(self):
        # a trailing comment on a secret line is no longer stripped, so it must fail the
        # format check at boot (the installer/example write secret lines without comments)
        with self.assertRaisesRegex(RuntimeError, "MASTER_KEY"):
            Config(env={"MASTER_KEY": self.FERNET_KEY + " # rotate-me"})
    def test_the_example_file_loads_and_has_no_inline_comments(self):
        text = open(os.path.join(ROOT, ".env.example"), encoding="utf-8").read()
        for raw in text.splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                self.assertNotRegex(line.partition("=")[2], r"\s#", f"inline comment: {line}")
        Config(env=parse_like_load_env(text))
    def test_load_env_script_strips_trailing_comments(self):
        ps = open(
            os.path.join(ROOT, "windows", "Load-Env.ps1"),
            encoding="utf-8",
        ).read()
        self.assertIn("$value = ($line.Substring($idx + 1) -replace '\\s+#.*$', '').Trim()", ps)
        self.assertIn("if ($key -in @('SECRET_KEY', 'MASTER_KEY'))", ps)
        ps.encode("ascii")
if __name__ == "__main__":
    unittest.main()
