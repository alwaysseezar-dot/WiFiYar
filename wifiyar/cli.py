"""Operations CLI:  python -m wifiyar.cli <command>   (run `--help`)."""
import argparse, getpass, json, os, sqlite3, sys
from . import db, util, audit, backup, routers, secrets_store, security, settings as settings_svc
from .config import Config
from .services import accounts, plans

def _conn(cfg):
    """Open the database and migrate it, taking a pre-migration backup first."""
    c = db.connect(cfg.DB_PATH)
    db.migrate(c, before_apply=lambda: backup.create(cfg, "pre-migration"))
    return c

def _pw(args, label="Password"):
    """Read a password from the environment variable named by --password-env, or ask twice on the terminal."""
    if getattr(args, "password_env", None):
        return os.environ[args.password_env]
    p = getpass.getpass(label + ": ")
    if p != getpass.getpass("Repeat: "):
        sys.exit("passwords differ")
    return p

def main(argv=None):
    """Command-line entry point: parse the subcommand and run it."""
    ap = argparse.ArgumentParser(prog="wifiyar")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    sub.add_parser(
        "audit-customer-credentials",
        help="report counts of legacy non-Latin usernames and canonical Iranian phone collisions without exposing personal data"
    )
    sub.add_parser("check")
    sub.add_parser("verify-audit")
    sub.add_parser("worker")
    sub.add_parser("watchdog")
    s = sub.add_parser("init")
    s.add_argument("--branch-code", default="main")
    s.add_argument("--branch-name", default="Main")
    s = sub.add_parser("create-owner")
    s.add_argument("username")
    s.add_argument("--name", default="Owner")
    s.add_argument("--password-env")
    s = sub.add_parser(
        "create-developer",
        help="create a global Developer account locally on the VPS (requires an existing active Owner)"
    )
    s.add_argument("username")
    s.add_argument("--name", default="Developer")
    s = sub.add_parser("reset-password")
    s.add_argument("username")
    s.add_argument("--password-env")
    s = sub.add_parser("add-branch")
    s.add_argument("code")
    s.add_argument("name")
    s = sub.add_parser("add-router")
    s.add_argument("code")
    s.add_argument("--name")
    s.add_argument("--branch", default="main")
    s.add_argument("--host", required=True)
    s.add_argument("--port", type=int, default=8729)
    s.add_argument("--username", required=True)
    s.add_argument("--no-tls", action="store_true")
    s.add_argument("--fingerprint")
    s.add_argument("--login-mode", default="api", choices=["api", "form"])
    s.add_argument("--password-env", help="read API password from this env var (else prompt)")
    s.add_argument("--secret-ref", help="env:NAME or file:/path instead of storing an encrypted password")
    s.add_argument(
        "--update",
        action="store_true",
        help="if the router code already exists, replace its address, password and pinned certificate instead of failing"
    )
    s = sub.add_parser("preflight")
    s.add_argument("router_code")
    sub.add_parser("seed-plans")
    sub.add_parser("seed-pi-cafe")
    s = sub.add_parser(
        "router-fasttrack", help="check (or with --apply fix) FastTrack so the hotspot speed limits work"
    )
    s.add_argument("router_code")
    s.add_argument("--apply", action="store_true")
    s = sub.add_parser(
        "selftest",
        help="automatic and guided checks of this PC, router, portal, customer site and operations; writes a report"
    )
    s.add_argument("router_code", nargs="?")
    s.add_argument(
        "--sections",
        default="0,1,2,3,4,5",
        help="comma list of sections; section 5 is automatic and read-only",
    )
    s.add_argument("--auto", action="store_true", help="no questions: only the automatic checks")
    s.add_argument(
        "--vps", action="store_true", help="the app runs on a VPS and reaches the router through the tunnel"
    )
    s.add_argument(
        "--cleanup", action="store_true", help="only remove leftover zz_selftest_* users from the router"
    )
    s = sub.add_parser("backup")
    s = sub.add_parser(
        "accept-key", help="after changing SECRET_KEY on purpose: stop the health warning (needs --yes)"
    )
    s.add_argument("--yes", action="store_true")
    s = sub.add_parser("restore")
    s.add_argument("file")
    s.add_argument("--yes", action="store_true")
    s = sub.add_parser("import-legacy")
    s.add_argument("old_db")
    a = ap.parse_args(argv)
    cfg = Config()

    if a.cmd == "restore":
        if not a.yes:
            sys.exit("refusing without --yes. STOP the web app and worker first.")
        print(json.dumps(backup.restore(cfg, a.file), indent=2))
        return
    if a.cmd == "worker":
        from .worker import run_forever
        from .web import build_gateway
        sys.exit(run_forever(cfg, build_gateway(cfg)) or 0)
    if a.cmd == "watchdog":
        from . import watchdog  # no migration here: this only reads the heartbeat and keeps one flag
        conn = db.connect(cfg.DB_PATH)
        try:
            print("worker:", watchdog.check(conn, cfg))
            print("web:", watchdog.check_web(conn, cfg))
        finally:
            conn.close()
        return
    if a.cmd == "audit-customer-credentials":
        # Deliberately do not call _conn(): it runs pending migrations first.
        # This audit must be safe to run on the pre-0039 production schema before rollout.
        conn = db.connect(cfg.DB_PATH)
        try:
            print(json.dumps(accounts.audit_customer_credentials(conn), indent=2))
        finally:
            conn.close()
        return
    c = _conn(cfg)
    if a.cmd == "migrate":
        print("schema version", db.schema_version(c))
    elif a.cmd == "init":
        c.execute(
            "INSERT OR IGNORE INTO branches(code,name,created_at) VALUES(?,?,?)",
            (a.branch_code, a.branch_name, util.iso())
        )
        print("branch ready:", a.branch_code)
    elif a.cmd == "add-branch":
        c.execute("INSERT INTO branches(code,name,created_at) VALUES(?,?,?)", (a.code, a.name, util.iso()))
        print("ok")
    elif a.cmd == "create-owner":
        sid = accounts.create_staff(c, cfg, a.username, a.name, "owner", _pw(a), must_change=False)
        audit.log(c, "staff.created", "staff", sid, {"via": "cli", "role": "owner"})
        print("owner created")
    elif a.cmd == "create-developer":
        # Bootstrap locally over SSH; never expose a web route that bypasses the normal 2FA gate.
        if not c.execute(
            "SELECT 1 FROM staff WHERE role='owner' AND active=1 LIMIT 1"
        ).fetchone():
            sys.exit("refusing: create an active Owner account before creating a Developer")
        password = _pw(a, "Temporary Developer password")
        with db.tx(c):
            # Recheck under the write lock so the prerequisite cannot disappear between check and insert.
            if not c.execute(
                "SELECT 1 FROM staff WHERE role='owner' AND active=1 LIMIT 1"
            ).fetchone():
                sys.exit("refusing: no active Owner account exists")
            sid = accounts.create_staff(
                c, cfg, a.username, a.name, "developer", password,
                branch_id=None, must_change=True
            )
            audit.log(c, "staff.created", "staff", sid, {"via": "cli", "role": "developer"})
        print("developer created; password change required at first login")
    elif a.cmd == "reset-password":
        r = c.execute(
            "SELECT id FROM staff WHERE username=?", (a.username,)
        ).fetchone() or sys.exit("no such user")
        accounts.reset_staff_password(c, cfg, r["id"], _pw(a, "New temporary password"))
        print("done (must change at next login)")
    elif a.cmd == "add-router":
        b = c.execute(
            "SELECT id FROM branches WHERE code=?", (a.branch,)
        ).fetchone() or sys.exit("unknown branch")
        pw = None if a.secret_ref else (
            os.environ[a.password_env] if a.password_env else getpass.getpass("RouterOS API password: ")
        )
        if c.execute("SELECT 1 FROM routers WHERE code=?", (a.code,)).fetchone():
            if not a.update:
                sys.exit(
                    f"router '{a.code}' already exists. Add --update to replace its address, password and pinned certificate."
                )
            if a.secret_ref:
                sys.exit("--update needs a password (not --secret-ref)")
            rid = routers.update_router_connection(
                c,
                cfg,
                a.code,
                host=a.host,
                username=a.username,
                password=pw,
                port=a.port,
                use_tls=not a.no_tls,
                tls_fingerprint=a.fingerprint
            )
            print("router updated, id", rid)
        else:
            rid = routers.create_router(c, cfg, branch_id=b["id"], code=a.code, name=a.name or a.code,
                host=a.host, port=a.port, username=a.username, password=pw, secret_ref=a.secret_ref,
                                        use_tls=not a.no_tls, tls_fingerprint=a.fingerprint,
                                        login_mode=a.login_mode)
            print("router id", rid)
    elif a.cmd == "preflight":
        from . import preflight
        r = c.execute(
            "SELECT * FROM routers WHERE code=?", (a.router_code,)
        ).fetchone() or sys.exit("unknown router code")
        checks = preflight.run(routers.build_adapter(cfg, r), r, cfg)
        for k in checks:
            print(
                {"ok": "[ OK ]", "warn": "[WARN]", "fail": "[FAIL]"}[k["status"]],
                k["title"],
                "-",
                k["detail"],
                ("\n        -> " + k["hint"]) if k["hint"] and k["status"] != "ok" else ""
            )
        v = preflight.verdict(checks)
        print("RESULT:", v)
        sys.exit(0 if v != "fail" else 2)
    elif a.cmd == "seed-pi-cafe":
        seed_pi_cafe(c)
    elif a.cmd == "router-fasttrack":
        r = c.execute(
            "SELECT * FROM routers WHERE code=?", (a.router_code,)
        ).fetchone() or sys.exit("unknown router code")
        ad = routers.build_adapter(cfg, r)
        try:
            rules = ad.fasttrack_rules()
            bad = [x for x in rules if not x["safe"]]
            if bad and a.apply:
                changed, manual = ad.exclude_guest_from_fasttrack()
                print(
                    f"FastTrack now skips the guest Wi-Fi in {len(changed)} rule(s)." + (
                        f" {len(manual)} rule(s) have their own interface conditions: check them in Winbox (IP > Firewall > Filter Rules)." if manual else ""
                    )
                )
                bad = [x for x in ad.fasttrack_rules() if not x["safe"]]
            print(
                "[ OK ] hotspot speed limits are not bypassed by FastTrack" if not bad else f"[WARN] {len(bad)} FastTrack rule(s) still cover the guest Wi-Fi: speed limits will not work" + (
                    "" if a.apply else " (run with --apply to fix)"
                )
            )
            sys.exit(0 if not bad else 2)
        finally:
            ad.close()
    elif a.cmd == "selftest":
        from . import selftest
        sys.exit(selftest.main(cfg, c, a))
    elif a.cmd == "seed-plans":
        # fixed hourly passes: the cashier sells them as one-time tokens (1 / 2 / 3 / 5 hours), the Wi-Fi
        # window sells the same ones online. The clock starts at the first connection.
        # PRICES ARE SAMPLES: change them in the panel (plans) before opening.
        for d in ({"code": f"h{h}", "name": f"{n} ساعته", "price": price, "time_seconds": 3600 * h,
            "validity_seconds": 86400, "down_kbps": 4096, "up_kbps": 2048, "devices": 1,
            "start_mode": "first_use", "sort_order": 10 + h}
                  for h, n, price in ((1, "یک", 15000), (2, "دو", 25000), (3, "سه", 35000), (5, "پنج", 50000))):
            try:
                plans.create(c, d)
            except plans.PlanError as e:
                print("skip", d["code"], e)
    elif a.cmd == "backup":
        print(json.dumps(backup.create(cfg, "manual", c), indent=2))
    elif a.cmd == "accept-key":
        if not a.yes:
            sys.exit("refusing without --yes. This tells the system the new SECRET_KEY is intended: unused tokens and "
                     "login codes made with the old key stay unusable (reissue them); nothing else changes.")
        changed = security.accept_key_fingerprint(c, cfg.SECRET_KEY)
        audit.log(c, "system.secret_key_accepted", "system", None, {"changed": changed})
        print(
            "the current SECRET_KEY is now the accepted one" if changed else "already the accepted key; nothing changed"
        )
    elif a.cmd == "verify-audit":
        ok, info = audit.verify_chain(c)
        print("INTACT rows=%s" % info if ok else "TAMPERED at id=%s" % info)
        sys.exit(0 if ok else 2)
    elif a.cmd == "check":
        from . import health
        st, d = health.check_database(c, cfg)
        print("database:", st, d)
        print("payment gateway:", cfg.PAYMENT_GATEWAY or "NOT CONFIGURED (online sales disabled)")
        print("production:", cfg.PRODUCTION, "| cookies secure:", cfg.COOKIE_SECURE)
    elif a.cmd == "import-legacy":
        import_legacy(c, cfg, a.old_db)

def import_legacy(c, cfg, path):
    """Import customers, staff, plans and remaining credit from the v3 prototype. Demo sales are NOT imported (they were never real revenue);
    old tokens cannot be migrated (their hash scheme differs) - reissue them. Existing password hashes keep working and are upgraded at first login."""
    o = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    o.row_factory = sqlite3.Row
    stats = {"customers": 0, "staff": 0, "plans": 0, "grants": 0, "skipped_unused_tokens": 0}
    rolemap = {"owner": "owner", "admin": "manager", "cashier": "cashier", "support": "support"}
    pm = {}
    with db.tx(c):
        for p in o.execute("SELECT * FROM plans"):
            try:
                pid = plans.create(c,
                                   {"code": f"legacy-{p['id']}", "name": p["name"], "price": int(p["price"]),
                                    "time_seconds": p["duration_minutes"] * 60, "data_bytes": p["data_mb"] * 1024 * 1024,
                                    "down_kbps": p["down_kbps"], "up_kbps": p["up_kbps"],
                                    "devices": p["devices"], "active": p["active"]})
                pm[p["id"]] = pid
                stats["plans"] += 1
            except plans.PlanError:
                pass
        um = {}
        for u in o.execute("SELECT * FROM users"):
            if u["role"] in rolemap:
                base = (u["phone"] or f"user{u['id']}").lower()
                name = "".join(ch for ch in base if ch.isalnum() or ch in "_.-") or f"user{u['id']}"
                c.execute(
                    "INSERT OR IGNORE INTO staff(username,name,role,password_hash,active,must_change_password,created_at) VALUES(?,?,?,?,?,1,?)",
                    (name, u["name"], rolemap[u["role"]], u["password_hash"], u["active"], util.iso())
                )
                stats["staff"] += 1
            else:
                cur = c.execute(
                    "INSERT OR IGNORE INTO accounts(kind,phone,name,password_hash,status,created_at) VALUES('registered',?,?,?,?,?)",
                    (
                        util.norm_phone(u["phone"]),
                        u["name"],
                        u["password_hash"],
                        "active" if u["active"] else "suspended",
                        util.iso()
                    )
                )
                row = accounts.find_by_phone(c, u["phone"], registered_only=True)
                if not row:
                    raise accounts.AccountError(
                        f"legacy customer {u['id']} could not be resolved after canonical phone normalization"
                    )
                um[u["id"]] = row["id"]
                stats["customers"] += 1
        for e in o.execute(
            "SELECT * FROM entitlements WHERE status IN ('ready','active') AND (minutes_remaining>0 OR data_remaining_mb>0)"
        ):
            if e["user_id"] not in um:
                continue
            from .services import credits
            snap = {
                "id": None,
                "name": "اعتبار منتقل‌شده",
                "time_seconds": e["minutes_remaining"] * 60,
                "data_bytes": e["data_remaining_mb"] * 1024 * 1024,
                "validity_seconds": 0,
                "down_kbps": 2048,
                "up_kbps": 512,
                "devices": 1
            }
            if not (snap["time_seconds"] or snap["data_bytes"]):
                continue
            gid = credits.create_grant(c, um[e["user_id"]], snap, source="import", note="imported from v3")
            stats["grants"] += 1
            if e["expires_at"]:
                from datetime import datetime, timezone
                d = datetime.fromisoformat(e["expires_at"])
                d = d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d
                c.execute("UPDATE credit_grants SET expires_at=? WHERE id=?", (util.iso(d), gid))
        stats["skipped_unused_tokens"] = o.execute(
            "SELECT COUNT(*) FROM tokens WHERE status='unused'"
        ).fetchone()[0]
        audit.log(c, "legacy.imported", "system", None, stats)
    print(json.dumps(stats, indent=2))

# code, name, capacity, base/hour, peak/hour, peak_from, peak_to, whole_only, needs_approval, kind, map_x%,
# map_y%
PI_CAFE = [
    # Numbers follow the café floor plan (site/pi-cafe-reservation/floorplan.jpg): only the 7 NUMBERED places
    # are bookable.
    # The desk by the entrance and the SafeBox have no number and are NOT bookable. Prices below are SAMPLES -
    # set the real ones in the panel.
    ("s1", "اتاق ۱ (دونفره)", 2, 220000, 330000, "18:00", "22:00", 1, 0, "room", 49.3, 77.6),
    ("s2", "اتاق ۲ (تک‌نفره)", 1, 150000, 220000, "18:00", "22:00", 1, 0, "room", 66.3, 77.6),
    ("s3", "اتاق ۳ (تک‌نفره)", 1, 150000, 220000, "18:00", "22:00", 1, 0, "room", 80.9, 77.6),
    ("s4", "اتاق ۴ (دونفره)", 2, 200000, 300000, "18:00", "22:00", 1, 0, "room", 68.6, 7.6),
    ("s5", "اتاق ۵ (دونفره)", 2, 200000, 300000, "18:00", "22:00", 1, 0, "room", 49.1, 7.6),
    ("s6", "اتاق ۶ (۵ نفره)", 5, 250000, 350000, "18:00", "22:00", 1, 0, "room", 31.3, 15.4),
    ("s7", "میز وسط ۷ · انتخاب صندلی", 13, 1500000, 2200000, "18:00", "22:00", 0, 1, "event", 83.4, 45.1)]
# where the earlier floor plan had them: a space still there was never moved, so it follows the new plan
_OLD_MAP = {"s1": (54.0, 70.5), "s2": (71.0, 70.0), "s3": (85.5, 70.0), "s4": (68.5, 13.5), "s5": (48.0, 13.5),
            "s6": (18.0, 21.0), "s7": (68.5, 42.0)}
# places for WALK-INS only (not on the reservation website). Prices are SAMPLES: set the real ones in the
# panel. Middle seats are priced per PERSON, the middle table as a whole.
WALK_IN = [  # code, name, capacity, base/hour, peak/hour, per_person, whole_only
    ("mid-seat", "صندلی‌های میز وسط (هر نفر)", 13, 40000, 60000, 1, 0),
    ("mid-table", "میز وسط (کامل)", 13, 250000, 350000, 0, 1)]
# spaces created by earlier seed versions (different numbering; one included the unnumbered entrance desk)
_OLD_SEED = {"اتاق ۱ · بالا چپ", "اتاق ۲ · بالا میانی", "اتاق ۳ · بالا راست", "اتاق ۴ · پایین چپ",
    "میز کنار ورودی · پایین چپ", "اتاق ۵ · پایین (دونفره)", "اتاق ۵ · پایین میانی",
             "اتاق ۶ · پایین راست (تک‌نفره)", "اتاق ۶ · پایین راست", "اتاق ۷ · پایین میانی (تک‌نفره)", "میز بزرگ ایونت · وسط سالن"}
def seed_pi_cafe(c):
    """Set up Cafe Pi's rooms and tables, retiring the old default spaces the café never edited (edited
    ones are left alone)."""
    retired = 0
    for r in c.execute(
        "SELECT id,name FROM resources WHERE code IN ('r1','r2','r3','r4','r5','r6','r7','event')"
    ).fetchall():
        # the café edited it: leave it alone
        if r["name"] not in _OLD_SEED:
            continue
        if c.execute("SELECT 1 FROM reservations WHERE resource_id=?", (r["id"],)).fetchone():
            c.execute("UPDATE resources SET active=0,code=NULL,name=name||' (قدیمی)' WHERE id=?", (r["id"],))
        else:
            c.execute("DELETE FROM resources WHERE id=?", (r["id"],))
        retired += 1
    n = 0
    for i, (code, name, cap, base, peak, pf, pt, whole, appr, kind, mx, my) in enumerate(PI_CAFE):
        ex = c.execute("SELECT id FROM resources WHERE code=?", (code,)).fetchone()
        if ex:
            old = _OLD_MAP[code]
            if code == "s7":
                c.execute("UPDATE resources SET capacity=13, whole_only=0, name='میز وسط ۷ · انتخاب صندلی' WHERE id=? AND capacity IN (10,11,13) AND whole_only=1",
                          (ex["id"],))
            c.execute("UPDATE resources SET map_x=?, map_y=? WHERE id=? AND map_x=? AND map_y=?",
                      (mx, my, ex["id"], *old))
            c.execute(
                "UPDATE resources SET map_x=COALESCE(map_x,?), map_y=COALESCE(map_y,?) WHERE id=?",
                (mx, my, ex["id"])
            )
            continue
        rid = c.execute("INSERT INTO resources(code,name,kind,capacity,price_per_hour,whole_only,needs_approval,sort_order,map_x,map_y,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        (code, name, kind, cap, base, whole, appr, 10 + i, mx, my, util.iso(),
                         util.iso())).lastrowid
        c.execute(
            "INSERT INTO price_rules(name,resource_id,days,from_time,to_time,mode,value,priority,created_at,updated_at) VALUES('ساعت شلوغ',?,'0123456',?,?,'price',?,100,?,?)",
            (rid, pf, pt, peak, util.iso(), util.iso())
        )
        n += 1
    for i, (code, name, cap, base, peak, pp, whole) in enumerate(WALK_IN):
        old_resource = c.execute("SELECT id,capacity FROM resources WHERE code=?", (code,)).fetchone()
        if old_resource:
            if code in ("mid-seat", "mid-table") and old_resource["capacity"] == 10:
                c.execute("UPDATE resources SET capacity=13 WHERE id=?", (old_resource["id"],))
            continue
        rid = c.execute(
            "INSERT INTO resources(code,name,kind,capacity,price_per_hour,per_person,whole_only,walkin_only,sort_order,created_at,updated_at) VALUES(?,?,'desk',?,?,?,?,1,?,?,?)",
            (code, name, cap, base, pp, whole, 100 + i, util.iso(), util.iso())
        ).lastrowid
        c.execute(
            "INSERT INTO price_rules(name,resource_id,days,from_time,to_time,mode,value,priority,created_at,updated_at) VALUES('ساعت شلوغ',?,'0123456','18:00','22:00','price',?,100,?,?)",
            (rid, peak, util.iso(), util.iso())
        )
        n += 1
    # Cafe Pi's first-run experience offers individual numbered chairs. Persist this default
    # only when the owner has never saved a preference; an explicit 0 remains an owner choice.
    if not c.execute("SELECT 1 FROM settings WHERE key='chair_booking_enabled'").fetchone():
        settings_svc.set_many(c, {"chair_booking_enabled": 1}, who="seed-pi-cafe")
    print(
        f"{n} spaces created, {retired} old sample spaces retired. Prices and rules: panel > قیمت‌گذاری شناور; positions: panel > اتاق‌ها و میزها."
    )

if __name__ == "__main__":
    main()
