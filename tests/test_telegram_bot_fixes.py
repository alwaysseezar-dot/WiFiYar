import unittest
from wifiyar.config import Config
from wifiyar import telegram

class TelegramBotConfigurationTests(unittest.TestCase):
    def test_private_management_does_not_require_group_chat(self):
        cfg = Config(
            env={
                "APP_ENV": "development",
                "TELEGRAM_TOKEN": "test-token",
                "TELEGRAM_CHAT_IDS": "",
                "TELEGRAM_STAFF_MAP": "123:1"
            }
        )
        self.assertTrue(telegram.polling_enabled(cfg))
        self.assertFalse(telegram.enabled(cfg))

    def test_no_token_disables_polling(self):
        cfg = Config(env={"APP_ENV": "development", "TELEGRAM_TOKEN": "", "TELEGRAM_CHAT_IDS": "-100123"})
        self.assertFalse(telegram.polling_enabled(cfg))

class TestAlertFallback(unittest.TestCase):
    def test_health_alerts_use_the_staff_bot_when_no_alert_bot_is_set(self):
        from wifiyar import alerts
        cfg = Config(
            env={"APP_ENV": "development", "TELEGRAM_TOKEN": "tok", "TELEGRAM_CHAT_IDS": "-1001,-1002"}
        )
        self.assertTrue(alerts.configured(cfg))
        self.assertEqual((cfg.ALERT_TELEGRAM_TOKEN, cfg.ALERT_TELEGRAM_CHAT_ID), ("tok", "-1001"))
    def test_explicit_alert_bot_is_kept_and_nothing_set_means_not_configured(self):
        from wifiyar import alerts
        cfg = Config(
            env={
                "APP_ENV": "development",
                "TELEGRAM_TOKEN": "tok",
                "TELEGRAM_CHAT_IDS": "-1001",
                "ALERT_TELEGRAM_TOKEN": "al",
                "ALERT_TELEGRAM_CHAT_ID": "-9"
            }
        )
        self.assertEqual((cfg.ALERT_TELEGRAM_TOKEN, cfg.ALERT_TELEGRAM_CHAT_ID), ("al", "-9"))
        self.assertFalse(alerts.configured(Config(env={"APP_ENV": "development"})))

if __name__ == "__main__":
    unittest.main()
