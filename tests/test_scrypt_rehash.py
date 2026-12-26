"""Stored scrypt parameters remain self-describing and are upgraded on successful login."""
import base64
import hashlib
import unittest
from tests.support.env import Env
from wifiyar import security
from wifiyar.services import accounts


class ScryptRehash(unittest.TestCase):
    def setUp(self):
        self.e = Env()

    def tearDown(self):
        self.e.close()

    def test_customer_hash_is_replaced_after_successful_login(self):
        account_id = self.e.customer("09120000009")
        salt = b"legacy-scrypt-salt"
        digest = hashlib.scrypt(b"customer-pass-1", salt=salt, n=2 ** 13, r=8, p=1,
                                dklen=32, maxmem=64 * 1024 * 1024)
        legacy = f"scrypt${2 ** 13}$8$1${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"
        self.e.conn.execute("UPDATE accounts SET password_hash=? WHERE id=?", (legacy, account_id))
        before = self.e.conn.execute(
            "SELECT password_hash FROM accounts WHERE id=?", (account_id,)
        ).fetchone()[0]
        status, _ = accounts.customer_login(self.e.conn, self.e.cfg, "09120000009", "customer-pass-1")
        after = self.e.conn.execute(
            "SELECT password_hash FROM accounts WHERE id=?", (account_id,)
        ).fetchone()[0]
        self.assertEqual(status, "ok")
        self.assertNotEqual(after, before)
        self.assertTrue(after.startswith(f"scrypt${security._N}${security._R}${security._P}$"))


if __name__ == "__main__":
    unittest.main()
