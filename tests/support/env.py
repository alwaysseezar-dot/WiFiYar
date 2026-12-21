import os, tempfile, shutil, datetime
from wifiyar import config, db, util, routers
from wifiyar.routers import AdapterPool
from wifiyar.routeros.adapter import RouterOSAdapter
from wifiyar.services import plans, accounts
from wifiyar.worker import Worker
from .fake_routeros import FakeRouterOS

T0 = datetime.datetime(2026, 11, 1, 9, 0, 0, tzinfo=datetime.timezone.utc)

class Clock:
    def __init__(self):
        self.t = T0
    def __call__(self):
        return self.t
    def advance(self, s):
        self.t += datetime.timedelta(seconds=s)

class Env:
    """Isolated DB + fake MikroTik + virtual clock. advance() moves app time and router time together."""
    def __init__(self, **cfgkw):
        self.dir = tempfile.mkdtemp(prefix="wy_")
        self.clock = Clock()
        util.set_clock(self.clock)
        self.cfg = config.Config(env={}, DB_PATH=os.path.join(self.dir, "t.db"),
            BACKUP_DIR=os.path.join(self.dir, "bk"), SECRET_KEY="test-secret-key-" + "x" * 32,
                                 INTERNET_PROBES="", POLL_INTERVAL="15", **{"SHIFT_REQUIRED": "0", **cfgkw})
        self.conn = db.connect(self.cfg.DB_PATH)
        db.migrate(self.conn)
        self.router = FakeRouterOS()
        self.conn.execute("INSERT INTO branches(code,name,created_at) VALUES('main','Main',?)", (util.iso(),))
        self.router_id = routers.create_router(self.conn, self.cfg, branch_id=1, code="r1", name="Router 1",
            host="127.0.0.1", port=self.router.port, use_tls=False,
                                               username="api", password="s3cret")
        self.pool = AdapterPool(self.cfg)
        self.worker = Worker(self.cfg, self.conn, self.pool)
        self.staff_id = self.add_staff("cashier1", "cashier")
    def add_staff(self, username, role, branch_id=None):
        return accounts.create_staff(
            self.conn,
            self.cfg,
            username,
            username,
            role,
            "a-very-long-passphrase",
            branch_id=branch_id,
            must_change=False
        )
    def staff(self, i=None):
        return self.conn.execute("SELECT * FROM staff WHERE id=?", (i or self.staff_id,)).fetchone()
    def plan(self, **kw):
        d = dict(
            code="p%d" % self.conn.execute("SELECT COUNT(*) FROM plans").fetchone()[0],
            name="Plan",
            price=10000,
            time_seconds=3600,
            data_bytes=0,
            down_kbps=2048,
            up_kbps=512,
            devices=1
        )
        d.update(kw)
        return plans.create(self.conn, d)
    def customer(self, phone="09120000001"):
        return accounts.register_customer(self.conn, self.cfg, "Ali", phone, "customer-pass-1")
    def routerrow(self):
        return self.conn.execute("SELECT * FROM routers WHERE id=?", (self.router_id,)).fetchone()
    def adapter(self):
        return self.pool.get(self.routerrow())
    def advance(self, seconds, in_bps=0, out_bps=0, step=15):
        """Move time in worker-sized steps, letting the router simulate traffic and the worker poll in between."""
        left = seconds
        while left > 0:
            s = min(step, left)
            self.router.advance(s, in_bps, out_bps)
            self.clock.advance(s)
            self.worker.tick()
            left -= s
    def close(self):
        self.pool.close()
        self.router.close()
        util.set_clock(None)
        self.conn.close()
        shutil.rmtree(self.dir, ignore_errors=True)
