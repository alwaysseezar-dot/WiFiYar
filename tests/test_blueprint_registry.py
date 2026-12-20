"""Protect the public route registry while the web modules are split by domain."""
import unittest

from tests.support.web import WebEnv


class BlueprintRegistry(unittest.TestCase):
    def test_api_and_admin_route_contracts_are_registered_once(self):
        env = WebEnv(gateway=False)
        try:
            rules = list(env.app.url_map.iter_rules())
            api_rules = [rule for rule in rules if rule.rule.startswith("/api/v1")]
            admin_rules = [rule for rule in rules if rule.rule.startswith("/admin")]

            self.assertEqual(len(api_rules), 107, "the API route inventory changed")
            self.assertEqual(len(admin_rules), 66, "the admin route inventory changed")

            for label, selected in (("API", api_rules), ("admin", admin_rules)):
                seen = set()
                for rule in selected:
                    methods = tuple(sorted(rule.methods - {"HEAD", "OPTIONS"}))
                    key = (rule.rule, methods)
                    self.assertNotIn(key, seen, f"duplicate {label} route: {key}")
                    seen.add(key)
        finally:
            env.close()


if __name__ == "__main__":
    unittest.main()
