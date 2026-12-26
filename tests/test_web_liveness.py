"""The web liveness route must be independent of Worker health."""
import unittest

from tests.support.web import WebEnv
from wifiyar import health


class WebLivenessTests(unittest.TestCase):
    def setUp(self):
        self.env = WebEnv(gateway=False)
        self.client = self.env.client()
        self.addCleanup(self.env.close)

    def test_live_is_200_when_the_flask_stack_and_database_answer(self):
        response = self.client.get("/live")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "ok"})

    def test_live_stays_healthy_when_only_the_worker_is_stale(self):
        self.env.worker._progress("last_good_step")
        self.env.clock.advance(health.WORKER_STALE_MIN_S + 1)

        live = self.client.get("/live")
        aggregate = self.client.get("/health")

        self.assertEqual(live.status_code, 200)
        self.assertEqual(aggregate.status_code, 503)
        self.assertEqual(aggregate.get_json(), {"status": "down"})

    def test_live_fails_when_database_connection_cannot_be_opened(self):
        original = self.env.cfg.DB_PATH
        self.env.cfg.DB_PATH = self.env.dir + "/missing/db.sqlite"
        try:
            response = self.client.get("/live")
            self.assertNotEqual(response.status_code, 200)
        finally:
            self.env.cfg.DB_PATH = original


if __name__ == "__main__":
    unittest.main()
