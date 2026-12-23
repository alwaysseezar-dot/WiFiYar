"""Regressions for missing-row handling in the shared branch_access() guard.

These cases are intentionally run separately from the full project suite.
"""
import unittest
from unittest.mock import patch

from tests.support.web import WebEnv
from wifiyar.services import accounts


class BranchAccessMissingRows(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)
        self.owner_id = self.e.add_staff("global-owner", "owner", branch_id=None)
        self.owner = self.e.client()
        self.owner.staff_login("global-owner")
        self.e.add_staff("branch-owner", "owner", branch_id=1)
        self.branch_owner = self.e.client()
        self.branch_owner.staff_login("branch-owner")

    def tearDown(self):
        self.e.close()

    def test_global_owner_gets_404_for_unknown_router_without_queue_side_effect(self):
        before = self.e.conn.execute(
            "SELECT COUNT(*) AS n FROM router_commands"
        ).fetchone()["n"]

        response = self.owner.jpost("/api/v1/routers/999999/sync", {})

        self.assertEqual(response.status_code, 404, response.get_data(as_text=True))
        after = self.e.conn.execute(
            "SELECT COUNT(*) AS n FROM router_commands"
        ).fetchone()["n"]
        self.assertEqual(after, before, "an unknown router must not enqueue a command")

    def test_global_owner_gets_404_for_unknown_staff(self):
        response = self.owner.jpost("/api/v1/staff/999999/active", {"active": False})

        self.assertEqual(response.status_code, 404, response.get_data(as_text=True))
        self.assertIsNone(
            self.e.conn.execute("SELECT id FROM staff WHERE id=999999").fetchone()
        )

    def test_global_owner_api_key_gets_404_for_unknown_customer(self):
        created = self.owner.jpost(
            "/api/v1/api-keys",
            {"name": "branch-access-regression", "scopes": ["customers:write"]},
        )
        self.assertEqual(created.status_code, 201, created.get_data(as_text=True))
        api_key = created.get_json()["data"]["api_key"]

        client = self.e.client()
        response = client.jpost(
            "/api/v1/customers/999999/status",
            {"status": "suspended"},
            headers={"Authorization": f"Bearer {api_key}"},
        )

        self.assertEqual(response.status_code, 404, response.get_data(as_text=True))
        self.assertIsNone(
            self.e.conn.execute("SELECT id FROM accounts WHERE id=999999").fetchone()
        )

    def test_staff_update_race_is_reported_as_not_found(self):
        target_id = self.e.add_staff("target-staff", "cashier", branch_id=None)

        with patch(
            "wifiyar.web.api_customers.accounts.set_staff_active",
            side_effect=accounts.AccountError("staff not found"),
        ):
            response = self.owner.jpost(
                f"/api/v1/staff/{target_id}/active", {"active": False}
            )

        self.assertEqual(response.status_code, 404, response.get_data(as_text=True))

    def test_branch_scoped_owner_still_gets_404_for_unknown_router_and_staff(self):
        router_response = self.branch_owner.jpost(
            "/api/v1/routers/999999/sync", {}
        )
        staff_response = self.branch_owner.jpost(
            "/api/v1/staff/999999/active", {"active": False}
        )

        self.assertEqual(
            router_response.status_code, 404, router_response.get_data(as_text=True)
        )
        self.assertEqual(
            staff_response.status_code, 404, staff_response.get_data(as_text=True)
        )

    def test_global_owner_can_still_sync_an_existing_router(self):
        response = self.owner.jpost(
            f"/api/v1/routers/{self.e.router_id}/sync", {}
        )

        self.assertEqual(response.status_code, 202, response.get_data(as_text=True))
        queued = self.e.conn.execute(
            "SELECT router_id,kind FROM router_commands ORDER BY id DESC LIMIT 1"
        ).fetchone()
        self.assertEqual((queued["router_id"], queued["kind"]), (self.e.router_id, "full_sync"))


if __name__ == "__main__":
    unittest.main()
