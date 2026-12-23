"""Version metadata regression for the Alpha 3.0.2 candidate."""
import unittest

from wifiyar import __version__


class VersionMetadata(unittest.TestCase):
    def test_project_version_is_alpha_3_0_2(self):
        self.assertEqual(__version__, "alpha-3.0.2")


if __name__ == "__main__":
    unittest.main()
