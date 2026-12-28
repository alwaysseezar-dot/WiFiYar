"""Disposable database acceptance for migration 0038.

This builds a database at schema version 37, inserts legacy account-scoped
session/usage rows, then applies the real 0038 migration through db.migrate.
No production database, file, credentials, or external service is used.
"""
import glob
import os
import shutil
import sqlite3
import tempfile
import unittest
from datetime import timedelta

from wifiyar import db, util


class TestReservationHotspotMigration0038(unittest.TestCase):
    def setUp(self):
        self.original_migrations_dir = db.MIGRATIONS_DIR
        self.temp_dir = tempfile.mkdtemp(prefix="wifiyar-r12-migration-")
        self.pre_0038_dir = os.path.join(self.temp_dir, "migrations-0037")
        os.makedirs(self.pre_0038_dir)
        self.conn = None

    def tearDown(self):
        if self.conn is not None:
            self.conn.close()
        db.MIGRATIONS_DIR = self.original_migrations_dir
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_0038_preserves_legacy_rows_and_adds_reservation_scope(self):
        source_files = sorted(glob.glob(os.path.join(self.original_migrations_dir, "*.sql")))
        pre_0038 = [
            path for path in source_files
            if int(os.path.basename(path).split("_", 1)[0]) < 38
        ]
        self.assertEqual(len(pre_0038), 37, "expected the complete migration history through 0037")
        for path in pre_0038:
            shutil.copy2(path, self.pre_0038_dir)

        database_path = os.path.join(self.temp_dir, "r12-acceptance.sqlite3")
        db.MIGRATIONS_DIR = self.pre_0038_dir
        self.conn = db.connect(database_path)
        db.migrate(self.conn)
        self.assertEqual(db.schema_version(self.conn), 37)

        now = util.iso()
        self.conn.execute(
            "INSERT INTO branches(code,name,created_at) VALUES('main','Main',?)", (now,)
        )
        self.conn.execute(
            """INSERT INTO routers(branch_id,code,name,host,port,username,secret_ref,created_at)
               VALUES(1,'r12','R-12 disposable router','127.0.0.1',8729,'test','env:NOT_USED',?)""",
            (now,)
        )
        self.conn.execute(
            "INSERT INTO accounts(phone,name,created_at) VALUES('09120000001','Legacy customer',?)",
            (now,)
        )
        self.conn.execute(
            """INSERT INTO sessions(
                   account_id,router_id,hs_user,router_session_id,started_at,last_seen_at
               ) VALUES(1,1,'wy1','legacy-r12-session',?,?)""",
            (now, now)
        )
        self.conn.execute(
            """INSERT INTO usage_records(
                   account_id,router_id,seconds,bytes_in,bytes_out,recorded_at
               ) VALUES(1,1,120,2048,4096,?)""",
            (now,)
        )

        db.MIGRATIONS_DIR = self.original_migrations_dir
        applied = db.migrate(self.conn)
        self.assertEqual(applied, ["0038_reservation_hotspot_isolation.sql"])
        self.assertEqual(db.schema_version(self.conn), 38)

        legacy_session = self.conn.execute(
            "SELECT account_id,router_id,hs_user,reservation_id FROM sessions"
        ).fetchone()
        self.assertEqual(
            tuple(legacy_session),
            (1, 1, "wy1", None),
            "legacy sessions must remain account-scoped; never guess a reservation"
        )
        legacy_usage = self.conn.execute(
            "SELECT account_id,router_id,seconds,bytes_in,bytes_out,reservation_id FROM usage_records"
        ).fetchone()
        self.assertEqual(tuple(legacy_usage), (1, 1, 120, 2048, 4096, None))

        resource_id = self.conn.execute(
            """INSERT INTO resources(
                   name,kind,capacity,price_per_hour,branch_id,code,created_at,updated_at
               ) VALUES('R-12 test room','room',2,1000,1,'r12-room',?,?)""",
            (now, now)
        ).lastrowid
        reservation_id = self.conn.execute(
            """INSERT INTO reservations(
                   public_id,resource_id,account_id,starts_at,ends_at,people,status,source,created_at
               ) VALUES('r12-migration-booking',?,?,?, ?,1,'confirmed','site',?)""",
            (resource_id, 1, now, util.iso(util.parse(now) + timedelta(days=1)), now)
        ).lastrowid

        self.conn.execute(
            """INSERT INTO reservation_router_accounts(
                   reservation_id,account_id,router_id,hs_user,updated_at
               ) VALUES(?,1,1,'wyrsv-migration-test',?)""",
            (reservation_id, now)
        )
        self.conn.execute(
            """INSERT INTO sessions(
                   account_id,router_id,hs_user,router_session_id,started_at,last_seen_at,reservation_id
               ) VALUES(1,1,'wyrsv-migration-test','r12-new-session',?,?,?)""",
            (now, now, reservation_id)
        )
        self.conn.execute(
            """INSERT INTO usage_records(
                   account_id,router_id,seconds,bytes_in,bytes_out,recorded_at,reservation_id
               ) VALUES(1,1,30,512,1024,?,?)""",
            (now, reservation_id)
        )

        scoped_session = self.conn.execute(
            "SELECT reservation_id FROM sessions WHERE router_session_id='r12-new-session'"
        ).fetchone()
        scoped_usage = self.conn.execute(
            "SELECT reservation_id FROM usage_records WHERE reservation_id=?", (reservation_id,)
        ).fetchone()
        self.assertEqual(scoped_session["reservation_id"], reservation_id)
        self.assertEqual(scoped_usage["reservation_id"], reservation_id)
        self.assertEqual(
            self.conn.execute("PRAGMA foreign_key_check").fetchall(),
            [],
            "the migrated disposable database must satisfy all foreign keys"
        )

        with self.assertRaises(sqlite3.IntegrityError):
            self.conn.execute(
                """INSERT INTO reservation_router_accounts(
                       reservation_id,account_id,router_id,hs_user,updated_at
                   ) VALUES(999,1,1,'wyrsv-invalid-fk',?)""",
                (now,)
            )


if __name__ == "__main__":
    unittest.main()
