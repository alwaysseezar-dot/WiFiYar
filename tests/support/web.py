import json, re
from wifiyar.web import create_app
from .env import Env
from .fake_zarinpal import FakeZarinpal

class WebEnv(Env):
    """Env + Flask app sharing the same DB/clock/router. `self.gw` is the Zarinpal test fixture when gateway=True."""
    def __init__(self, gateway=True, **kw):
        self.gw = FakeZarinpal() if gateway else None
        ov = {"DB_PATH": None}
        super().__init__(**kw)
        ov = {
            "DB_PATH": self.cfg.DB_PATH,
            "BACKUP_DIR": self.cfg.BACKUP_DIR,
            "SECRET_KEY": self.cfg.SECRET_KEY,
            "INTERNET_PROBES": "",
            "PUBLIC_BASE_URL": "http://portal.test",
            "SHIFT_REQUIRED": self.cfg.SHIFT_REQUIRED and "1" or "0"
        }
        ov.update({k.upper(): v for k, v in kw.items()})   # e.g. TELEGRAM_* for the staff bot
        if gateway:
            ov.update(
                PAYMENT_GATEWAY="zarinpal",
                ZARINPAL_MERCHANT_ID=self.gw.merchant,
                ZARINPAL_API_BASE=self.gw.url,
                ZARINPAL_STARTPAY_BASE="https://pay.example"
            )
        self.app = create_app(ov, env={})
        self.app.testing = False
        from wifiyar.payments import service as pay
        self.gateway = self.app.extensions["wy"].gateway
    def client(self):
        return Web(self.app)
    def close(self):
        self.app.extensions["wy"].pool.close()
        if self.gw:
            self.gw.close()
        super().close()

class Web:
    def __init__(self, app):
        self.c = app.test_client()
    def get(self, path, **kw):
        return self.c.get(path, **kw)
    def csrf(self, page="/portal/"):
        r = self.c.get(page)
        m = re.search(r'name="csrf_token" value="([0-9a-f]+)"', r.get_data(as_text=True))
        if m:
            return m.group(1)
        return self.c.get("/api/v1/csrf").get_json()["data"]["csrf_token"]
    def post(self, path, data=None, page=None, token=True, **kw):
        d = dict(data or {})
        if token is True:
            d["csrf_token"] = self.csrf(page or "/portal/")
        return self.c.post(path, data=d, **kw)
    def jpost(self, path, obj=None, method="post", headers=None, csrf=True):
        h = dict(headers or {})
        if csrf and "Authorization" not in h:
            h["X-CSRF-Token"] = self.c.get("/api/v1/csrf").get_json()["data"]["csrf_token"]
        return getattr(self.c, method)(
            path, data=json.dumps(obj or {}), content_type="application/json", headers=h
        )
    def staff_login(self, username, password="a-very-long-passphrase"):
        r = self.jpost("/api/v1/auth/login", {"username": username, "password": password})
        assert r.status_code == 200, r.get_data(as_text=True)
        return r.get_json()["data"]
    def portal_entry(
        self,
        router="r1",
        mac="aa:bb:cc:00:00:01",
        ip="10.5.0.10",
        login_url="http://10.5.0.1/login",
        orig="http://example.com/"
    ):
        return self.c.get(
            f"/portal/r/{router}",
            query_string={"mac": mac, "ip": ip, "link-login-only": login_url, "link-orig": orig}
        )
