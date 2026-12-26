"""Version metadata regression for the Alpha 7.0.0 candidate."""
import unittest

from wifiyar import __version__


class VersionMetadata(unittest.TestCase):
    def test_project_version_is_alpha_7_0_0(self):
        self.assertEqual(__version__, "alpha-7.0.0")


if __name__ == "__main__":
    unittest.main()
