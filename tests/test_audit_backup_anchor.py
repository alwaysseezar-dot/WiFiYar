"""Audit cursor is an optimization; full verification and backup-sidecar anchoring remain authoritative."""
import json
import os
import tempfile
import unittest
from tests.support.env import Env
from wifiyar import audit, backup, util


class AuditBackupAnchor(unittest.TestCase):
    def setUp(self):
        self.e = Env()

    def tearDown(self):
        self.e.close()

    def test_phone_like_keys_are_redacted_from_audit_details(self):
        # regression: raw customer phone numbers were written into audit_log details forever;
        # phone/mobile/msisdn keys now redact like passwords do
        out = audit._redact({
            "phone": "09121234567",
            "nested": {"mobile": "09129876543", "note": "ok"},
            "list": [{"msisdn": "09120000000"}],
        })
        self.assertEqual(out["phone"], "***")
        self.assertEqual(out["nested"]["mobile"], "***")
        self.assertEqual(out["nested"]["note"], "ok")
        self.assertEqual(out["list"][0]["msisdn"], "***")

    def test_customer_actor_name_is_never_the_raw_phone(self):
        # regression: _ctx stamped the customer's raw phone as actor_name on every action
        from tests.support.web import WebEnv
        from flask import g
        e = WebEnv(gateway=False)
        try:
            with e.app.test_request_context("/"):
                g.customer = {"id": 7, "phone": "09121234567", "name": None}
                ctx = audit._ctx()
            self.assertEqual(ctx["actor_type"], "customer")
            self.assertNotIn("09121234567", str(ctx.get("actor_name")))
            # walk-in accounts created without a name carry the phone AS the name: same leak
            with e.app.test_request_context("/"):
                g.customer = {"id": 7, "phone": "09121234567", "name": "09121234567"}
                ctx = audit._ctx()
            self.assertNotIn("09121234567", str(ctx.get("actor_name")))
            # Formatting and a display name containing the number must not bypass the privacy guard.
            for display_name in ("+98 912 123 4567", "Ali (0912-123-4567)"):
                with e.app.test_request_context("/"):
                    g.customer = {"id": 7, "phone": "09121234567", "name": display_name}
                    ctx = audit._ctx()
                self.assertNotIn("09121234567", str(ctx.get("actor_name")))
        finally:
            e.close()

    def test_customer_login_audit_name_is_never_the_raw_phone(self):
        # regression (second site of the same bug): portal._login_ok stamped the raw phone as
        # actor_name on every customer.login row, bypassing audit._ctx's fix
        from tests.support.web import WebEnv
        from wifiyar.services import accounts
        e = WebEnv(gateway=False)
        try:
            accounts.register_customer(
                e.conn, e.cfg, "Ali", "09121234567", "Test2026ab-pass", username="ali2026"
            )
            w = e.client()
            w.portal_entry()
            w.post("/portal/login", {"username": "ali2026", "password": "Test2026ab-pass"})
            names = [
                r[0] for r in e.conn.execute(
                    "SELECT actor_name FROM audit_log WHERE action='customer.login' AND actor_type='customer'"
                )
            ]
            self.assertTrue(names, "the login was audited")
            self.assertNotIn("09121234567", names)
            # walk-in created with no name: its stored name is the phone number itself
            wid, _created = accounts.create_walkin(e.conn, "", "09129876543")
            accounts.reset_customer_password(e.conn, e.cfg, wid, "Walkin2026-pass")
            w2 = e.client()
            w2.portal_entry()
            w2.post("/portal/login", {"username": "09129876543", "password": "Walkin2026-pass"})
            names = [
                r[0] for r in e.conn.execute(
                    "SELECT actor_name FROM audit_log WHERE action='customer.login' AND actor_type='customer'"
                )
            ]
            self.assertNotIn("09129876543", names, "walk-in name==phone must not be stamped raw either")
        finally:
            e.close()

    def test_incremental_checkpoint_and_periodic_full_verification(self):
        audit.log(self.e.conn, "test.one", "test", 1, {"ok": True})
        last_id = self.e.conn.execute("SELECT MAX(id) FROM audit_log").fetchone()[0]
        progress = []
        self.assertEqual(
            audit.verify_incremental(self.e.conn, on_progress=lambda: progress.append("incremental")),
            (True, last_id)
        )
        self.assertTrue(progress, "incremental verification should report progress")
        audit.log(self.e.conn, "test.two", "test", 2, {"ok": True})
        last_id = self.e.conn.execute("SELECT MAX(id) FROM audit_log").fetchone()[0]
        self.assertEqual(audit.verify_incremental(self.e.conn), (True, last_id))
        progress.clear()
        self.assertTrue(audit.full_verify_and_checkpoint(
            self.e.conn, on_progress=lambda: progress.append("full")
        )[0])
        self.assertTrue(progress, "full verification should report progress")
        # Simulate a DB administrator who can alter the schema and bypass application append-only triggers.
        # The same-database cursor cannot detect rewrites before its checkpoint; full verification can.
        self.e.conn.execute("DROP TRIGGER trg_audit_noupdate")
        self.e.conn.execute("UPDATE audit_log SET action='tampered' WHERE id=1")
        self.assertEqual(audit.verify_incremental(self.e.conn), (True, last_id))
        self.assertFalse(audit.full_verify_and_checkpoint(self.e.conn)[0])

    def test_backup_manifest_describes_the_exact_snapshot_and_is_copied_offsite(self):
        audit.log(self.e.conn, "test.backup", "test", 1, {})
        offsite = tempfile.mkdtemp(prefix="wy_offsite_")
        self.e.cfg.BACKUP_COPY_DIR = offsite
        progress = []
        info = backup.create(self.e.cfg, "manual", self.e.conn, progress=lambda: progress.append("backup"))
        self.assertTrue(progress, "backup creation/verification should report progress")
        sidecar = os.path.join(self.e.cfg.BACKUP_DIR, info["filename"] + ".json")
        with open(sidecar, encoding="utf-8") as fh:
            manifest = json.load(fh)
        self.assertEqual(manifest["sha256"], info["sha256"])
        rows = self.e.conn.execute("SELECT id,row_hash FROM audit_log ORDER BY id").fetchall()
        self.assertEqual(manifest["audit_snapshot"]["row_count"], len(rows))
        self.assertEqual(manifest["audit_snapshot"]["first_id"], rows[0]["id"])
        self.assertEqual(manifest["audit_snapshot"]["last_id"], rows[-1]["id"])
        self.assertEqual(manifest["audit_snapshot"]["head_hash"], rows[-1]["row_hash"])
        self.assertTrue(os.path.exists(os.path.join(offsite, info["filename"])))
        self.assertTrue(os.path.exists(os.path.join(offsite, info["filename"] + ".json")))


if __name__ == "__main__":
    unittest.main()
