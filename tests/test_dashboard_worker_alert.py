"""Cashiers must receive a clear dashboard warning when the shared Worker is stale."""
import unittest

from tests.support.web import WebEnv
from wifiyar import health


class DashboardWorkerAlertTests(unittest.TestCase):
    """Cover Worker outage visibility for branch-scoped staff."""

    def setUp(self):
        self.env = WebEnv(gateway=False)
        self.env.add_staff("branch-cashier", "cashier", branch_id=1)
        self.client = self.env.client()
        self.addCleanup(self.env.close)

    def test_branch_cashier_sees_worker_outage_warning(self):
        self.env.worker._progress("last-good-step")
        self.env.clock.advance(health.worker_stale_after(self.env.cfg))
        self.client.staff_login("branch-cashier")

        response = self.client.get("/admin/")
        body = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn('role="alert"', body)
        self.assertIn("کارهای پس‌زمینه در دسترس نیستند", body)
        self.assertIn("پردازش‌های خودکار ممکن است با تأخیر انجام شوند", body)

    def test_worker_recovery_clears_the_cashier_warning(self):
        self.env.worker._progress("last-good-step")
        self.env.clock.advance(health.worker_stale_after(self.env.cfg))
        self.client.staff_login("branch-cashier")

        down = self.client.get("/admin/")
        self.assertIn("کارهای پس‌زمینه در دسترس نیستند", down.get_data(as_text=True))

        self.env.worker._progress("recovered-step")
        recovered = self.client.get("/admin/")
        self.assertEqual(recovered.status_code, 200)
        self.assertNotIn("کارهای پس‌زمینه در دسترس نیستند", recovered.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
