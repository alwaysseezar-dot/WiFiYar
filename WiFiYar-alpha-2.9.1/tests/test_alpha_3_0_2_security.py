"""Focused regression coverage for the Alpha 3.0.2 security hardening."""
import tempfile
import unittest
from unittest import mock

from tests.test_reservations import Base as ReservationBase
from tests.support.web import WebEnv
from tools import review_probes


class TestProtectedAdminRedirects(ReservationBase):
    def test_reservation_action_uses_fixed_internal_redirect(self):
        self.assertEqual(self.book(self.r1, self.at(10)).status_code, 201)
        rid = self.rows()[0]["id"]
        response = self.o.post(
            f"/admin/reservations/{rid}/confirm",
            {},
            page="/admin/reservations",
            headers={"Referer": "http://localhost/admin/queue"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/admin/reservations")

    def test_customer_kick_uses_fixed_internal_redirect(self):
        response = self.o.post(
            f"/admin/customers/{self.aid}/kick",
            {},
            page="/admin/sessions",
            headers={"Referer": "http://localhost/admin/queue"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/admin/sessions")


class TestOverflowLogging(unittest.TestCase):
    def setUp(self):
        self.e = WebEnv(gateway=False)

    def tearDown(self):
        self.e.close()

    def test_overflow_log_omits_untrusted_path_and_exception_message(self):
        handler = self.e.app.error_handler_spec[None][OverflowError][None]
        with self.e.app.test_request_context(
            "/normal",
            method="GET",
            environ_overrides={"PATH_INFO": "/normal\r\nFORGED-LOG-ENTRY"}
        ):
            with mock.patch.object(self.e.app.logger, "warning") as warning:
                response = handler(OverflowError("SECRET-ERROR-MARKER\r\nFORGED"))
        self.assertEqual(response.status_code, 400)
        logged = repr(warning.call_args)
        self.assertNotIn("FORGED-LOG-ENTRY", logged)
        self.assertNotIn("SECRET-ERROR-MARKER", logged)


class TestReviewProbeTemporaryDatabase(unittest.TestCase):
    def test_review_probe_does_not_use_unsafe_mktemp(self):
        with mock.patch.object(
            tempfile,
            "mktemp",
            side_effect=AssertionError("mktemp must not be used")
        ):
            status, detail = review_probes.r201()
        self.assertEqual(status, "PASS", detail)


if __name__ == "__main__":
    unittest.main()
