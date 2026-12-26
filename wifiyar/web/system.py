"""Public system endpoints: the home redirect and the health check."""
from flask import Blueprint, g, jsonify, redirect, url_for
from .. import health
from . import wy

bp = Blueprint("system", __name__)

@bp.get("/")
def index():
    """Send the root URL to the customer portal home."""
    return redirect(url_for("portal.home"))

@bp.get("/live")
def liveness():
    """Return 200 when the Flask request stack and database connection can answer."""
    g.conn.execute("SELECT 1").fetchone()
    return jsonify({"status": "ok"})


@bp.get("/health")
def public_health():
    """Unauthenticated liveness: status only, no internals (use /api/v1/health with credentials for details)."""
    st, _ = health.overall(g.conn, wy().cfg)
    r = jsonify({"status": st})
    r.status_code = 503 if st == "down" else 200
    return r
