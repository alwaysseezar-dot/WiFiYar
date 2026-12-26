"""The café timezone is shared by reservations, seats and food services."""
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfoNotFoundError

from wifiyar import util


class CafeTimezoneTests(unittest.TestCase):
    def test_timezone_helper_returns_configured_zone_info(self):
        cfg = SimpleNamespace(TIMEZONE="Asia/Tehran")
        zone = util.cafe_timezone(cfg)

        self.assertEqual(zone.key, "Asia/Tehran")
        self.assertEqual(
            datetime(2026, 12, 26, 12, tzinfo=timezone.utc).astimezone(zone).utcoffset().total_seconds(),
            3.5 * 60 * 60,
        )

    def test_invalid_timezone_is_not_silently_replaced(self):
        cfg = SimpleNamespace(TIMEZONE="Not/A_Real_Zone")
        with self.assertRaises(ZoneInfoNotFoundError):
            util.cafe_timezone(cfg)


if __name__ == "__main__":
    unittest.main()
