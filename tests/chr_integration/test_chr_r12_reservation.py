"""Reservation-principal reconciliation against the disposable GitHub CHR.

The test uses the application's reservation reconciliation function and a real
RouterOS API-SSL connection with a pinned SHA-256 certificate. It is opt-in,
loopback-forwarded only, and the workflow destroys the CHR after the job.
"""
import os
import re
import unittest
from datetime import timedelta

from tests.support.env import Env
from wifiyar import routers, util
from wifiyar.routers import AdapterPool
from wifiyar.routeros.adapter import RouterOSAdapter
from wifiyar.services import credits
from wifiyar.sync import reconcile


def _chr_enabled():
    return os.environ.get("WIFIYAR_CHR_TEST_APPROVED") == "YES"


@unittest.skipUnless(_chr_enabled(), "requires the dedicated disposable CHR workflow")
class TestReservationIdentityOnCHR(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        required = (
            "WIFIYAR_CHR_HOST",
            "WIFIYAR_CHR_PORT",
            "WIFIYAR_CHR_USERNAME",
            "WIFIYAR_CHR_PASSWORD",
            "WIFIYAR_CHR_EXPECTED_VERSION",
            "WIFIYAR_CHR_USE_TLS",
            "WIFIYAR_CHR_TLS_FINGERPRINT",
        )
        missing = [key for key in required if not os.environ.get(key)]
        if missing:
            raise RuntimeError("Missing CHR integration settings: " + ", ".join(missing))

        cls.host = os.environ["WIFIYAR_CHR_HOST"]
        cls.port = int(os.environ["WIFIYAR_CHR_PORT"])
        cls.username = os.environ["WIFIYAR_CHR_USERNAME"]
        cls.password = os.environ["WIFIYAR_CHR_PASSWORD"]
        cls.expected_version = os.environ["WIFIYAR_CHR_EXPECTED_VERSION"]
        if cls.host not in {"127.0.0.1", "::1", "localhost"}:
            raise RuntimeError("CHR API-SSL credentials are permitted only on loopback")
        if os.environ["WIFIYAR_CHR_USE_TLS"].lower() not in {"1", "true", "yes"}:
            raise RuntimeError("CHR reservation integration requires TLS")
        cls.tls_fingerprint = os.environ["WIFIYAR_CHR_TLS_FINGERPRINT"]
        if not re.fullmatch(r"[0-9a-fA-F:]{64,95}", cls.tls_fingerprint):
            raise RuntimeError("Invalid CHR TLS fingerprint format")

        probe = RouterOSAdapter(
            cls.host, cls.port, cls.username, cls.password,
            use_tls=True, timeout=10.0, tls_fingerprint=cls.tls_fingerprint,
            tls_verify=True, hotspot_server="all"
        )
        try:
            resource = probe.system_resource()
            if "CHR" not in str(resource.get("board", "")).upper():
                raise RuntimeError("Refusing R-12 mutations: target does not identify itself as CHR")
            actual_version = str(resource.get("version", "")).split()[0]
            if actual_version != cls.expected_version:
                raise RuntimeError(
                    f"CHR version mismatch: expected {cls.expected_version}, "
                    f"received {actual_version or 'unknown'}"
                )
            if not isinstance(probe.hotspot_servers(), list):
                raise RuntimeError("Unexpected RouterOS HotSpot response")
        finally:
            probe.close()

    def setUp(self):
        self.env = Env()
        self.reservation_ids = []
        try:
            # Replace only the test fixture's fake endpoint with this run's disposable CHR.
            self.env.pool.close()
            routers.update_router_connection(
                self.env.conn,
                self.env.cfg,
                "r1",
                host=self.host,
                port=self.port,
                username=self.username,
                password=self.password,
                use_tls=True,
                tls_verify=True,
                tls_fingerprint=self.tls_fingerprint,
            )
            self.env.conn.execute(
                "UPDATE routers SET hotspot_server='all' WHERE code='r1'"
            )
            self.env.pool = AdapterPool(self.env.cfg)
            self.router = self.env.routerrow()
            self.adapter = self.env.pool.get(self.router)
        except BaseException:
            self.env.close()
            raise

    def tearDown(self):
        try:
            for reservation_id in self.reservation_ids:
                row = self.env.conn.execute(
                    "SELECT hs_user FROM reservation_router_accounts WHERE reservation_id=?",
                    (reservation_id,)
                ).fetchone()
                if row:
                    try:
                        self.adapter.remove_user(row["hs_user"])
                    except Exception:
                        pass
        finally:
            self.env.close()

    def _booking_with_grant(self, account_id, suffix):
        now = util.now()
        starts_at = util.iso(now - timedelta(minutes=5))
        ends_at = util.iso(now + timedelta(hours=1))
        resource_id = self.env.conn.execute(
            """INSERT INTO resources(
                   code,name,kind,capacity,price_per_hour,branch_id,created_at,updated_at
               ) VALUES(?,?,'room',2,1000,1,?,?)""",
            (f"r12-{suffix}", f"R-12 CHR {suffix}", util.iso(), util.iso())
        ).lastrowid
        reservation_id = self.env.conn.execute(
            """INSERT INTO reservations(
                   public_id,resource_id,account_id,starts_at,ends_at,people,status,source,created_at
               ) VALUES(?,?,?,?,?,1,'confirmed','site',?)""",
            (f"r12-chr-{suffix}", resource_id, account_id, starts_at, ends_at, util.iso())
        ).lastrowid
        self.reservation_ids.append(reservation_id)

        snapshot = {
            "name": f"R-12 CHR grant {suffix}",
            "time_seconds": 1800,
            "data_bytes": 1_048_576,
            "down_kbps": 512,
            "up_kbps": 256,
            "devices": 2,
            "time_mode": "connected",
            "start_mode": "purchase",
            "validity_seconds": 0,
            "branch_id": 1,
        }
        grant_id = credits.create_grant(
            self.env.conn,
            account_id,
            snapshot,
            source="adjustment",
            branch_id=1,
            note=f"disposable CHR acceptance {suffix}",
        )
        self.env.conn.execute(
            """UPDATE credit_grants
               SET reservation_id=?,valid_from=?,expires_at=?
               WHERE id=?""",
            (reservation_id, util.iso(now - timedelta(minutes=10)), ends_at, grant_id)
        )
        return reservation_id

    def test_two_reservation_principals_are_isolated_on_router_and_revoke_independently(self):
        account_id = self.env.customer("09120000011")
        first_id = self._booking_with_grant(account_id, "one")
        second_id = self._booking_with_grant(account_id, "two")
        router = self.env.routerrow()

        first = reconcile.reconcile_reservation(
            self.env.conn, self.env.cfg, self.adapter, router, first_id, create=True
        )
        second = reconcile.reconcile_reservation(
            self.env.conn, self.env.cfg, self.adapter, router, second_id, create=True
        )
        self.assertEqual(first["state"], "enabled")
        self.assertEqual(second["state"], "enabled")

        first_principal = reconcile.get_rra(self.env.conn, router, first_id)
        second_principal = reconcile.get_rra(self.env.conn, router, second_id)
        self.assertIsNotNone(first_principal)
        self.assertIsNotNone(second_principal)
        self.assertNotEqual(first_principal["hs_user"], second_principal["hs_user"])
        self.assertNotEqual(first_principal["hs_user"], f"wy{account_id}")
        self.assertNotEqual(second_principal["hs_user"], f"wy{account_id}")

        first_user = self.adapter.get_user(first_principal["hs_user"])
        second_user = self.adapter.get_user(second_principal["hs_user"])
        self.assertIsNotNone(first_user, "the first reservation identity must exist on RouterOS")
        self.assertIsNotNone(second_user, "the second reservation identity must exist on RouterOS")
        self.assertFalse(first_user["disabled"])
        self.assertFalse(second_user["disabled"])
        self.assertEqual(first_user["limit_uptime_s"], 1800)
        self.assertEqual(second_user["limit_uptime_s"], 1800)
        self.assertEqual(first_user["limit_bytes_total"], 1_048_576)
        self.assertEqual(second_user["limit_bytes_total"], 1_048_576)

        self.assertEqual(
            len(credits.usable_grants_for_reservation(self.env.conn, account_id, first_id, 1)), 1
        )
        self.assertEqual(
            len(credits.usable_grants_for_reservation(self.env.conn, account_id, second_id, 1)), 1
        )
        self.assertEqual(
            credits.usable_grants(self.env.conn, account_id, 1),
            [],
            "reservation allowances must not leak into the ordinary account wallet",
        )

        self.env.conn.execute(
            "UPDATE reservations SET status='cancelled' WHERE id=?", (first_id,)
        )
        revoked = reconcile.reconcile_reservation(
            self.env.conn, self.env.cfg, self.adapter, router, first_id
        )
        self.assertEqual(revoked["state"], "purged")
        self.assertIsNone(self.adapter.get_user(first_principal["hs_user"]))
        self.assertIsNotNone(
            self.adapter.get_user(second_principal["hs_user"]),
            "revoking one reservation must not remove the other reservation's RouterOS user",
        )


if __name__ == "__main__":
    unittest.main()
