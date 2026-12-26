"""A code typed with Persian or Arabic digits is the same code."""
import unittest

from wifiyar import util


class CodeDigits(unittest.TestCase):
    def test_token_hash_accepts_persian_and_arabic_digits(self):
        ascii_hash = util.token_hash("k", "ABCD-2345")
        self.assertEqual(util.token_hash("k", "ABCD-۲۳۴۵"), ascii_hash)
        self.assertEqual(util.token_hash("k", "abcd ٢٣٤٥"), ascii_hash)


if __name__ == "__main__":
    unittest.main()
