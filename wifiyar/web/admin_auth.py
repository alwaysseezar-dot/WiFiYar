"""ADMIN routes: auth domain."""
from .admin import bp
from .admin_common import *

@bp.route("/login", methods=["GET", "POST"])
@public_page
def login():
    """Staff login page: rate-limited, audits failed and successful attempts, and opens the dashboard on success."""
    cfg = wy().cfg
    if request.method == "POST":
        name = request.form.get("username", "")
        if security.login_blocked(g.conn, cfg, client_ip(), name):
            abort(429)
        flooded = security.login_flooded(g.conn, cfg, client_ip(), name)
        if flooded:
            security.flooded_login_delay()          # a flood of made-up names: no hashing, same answer and timing
            st, row = "bad", None
        else:
            st, row = accounts.staff_login(
                g.conn,
                cfg,
                request.form.get("username", ""),
                request.form.get("password", ""),
                request.form.get("totp", "")
            )
        if st == "ok":
            set_session("staff", row["id"], cfg.STAFF_ABSOLUTE_H * 3600, replace_token=g.staff_token)
            audit.log(
                g.conn,
                "staff.login",
                "staff",
                row["id"],
                {},
                actor={"actor_type": "staff", "actor_id": str(row["id"]), "actor_name": row["username"]}
            )
            return redirect(url_for("admin.dashboard"))
        if st == "totp_not_enrolled":
            flash("برای این حساب، ابتدا باید ورود دومرحله‌ای از یک شبکهٔ مورداعتماد فعال شود.", "error")
            return render_template("admin/login.html")
        security.login_failed(g.conn, cfg, client_ip(), name)
        if not flooded:                              # a flood must not also fill the audit log
            audit.log(
                g.conn,
                "staff.login_failed",
                "staff",
                None,
                {"username": request.form.get("username", "")[:40], "reason": st}
            )
        flash("نام کاربری یا رمز عبور نادرست است." if st != "locked" else "حساب موقتاً قفل شده است.", "error")
    return render_template("admin/login.html")

@bp.post("/logout")
@public_page
def logout():
    """Sign the staff member out: audit entry, revoke the session and drop the cookie."""
    if g.staff:
        audit.log(g.conn, "staff.logout", "staff", g.staff["id"])
    security.destroy_session(g.conn, g.staff_token)
    g.cookies.append(("staff", None, 0))
    return redirect(url_for("admin.login"))

@bp.route("/password", methods=["GET", "POST"])
@staff_page(None)
def password():
    """Change the staff member's own password; on success the cookie is dropped and they sign in again."""
    if request.method == "POST":
        try:
            accounts.change_staff_password(
                g.conn, wy().cfg, g.staff["id"], request.form.get("old", ""), request.form.get("new", "")
            )
            g.cookies.append(("staff", None, 0))
            flash("رمز تغییر کرد؛ دوباره وارد شوید.", "success")
            return redirect(url_for("admin.login"))
        except accounts.AccountError as e:
            flash(str(e), "error")
    return render_template("admin/password.html")

@bp.route("/2fa", methods=["GET", "POST"])
@staff_page(None)
def twofa():
    """Enable or disable two-step login (TOTP) for the signed-in staff member."""
    cfg = wy().cfg
    act = request.form.get("act")
    if request.method == "POST":
        try:
            if act == "start":
                accounts.totp_begin(g.conn, cfg, g.staff["id"])
            elif act == "enable":
                accounts.totp_enable(g.conn, cfg, g.staff["id"], request.form.get("code", ""))
                flash("ورود دو مرحله‌ای فعال شد ✓", "success")
            elif act == "disable":
                accounts.totp_disable(
                    g.conn, cfg, g.staff["id"], request.form.get("password", ""), request.form.get("code", "")
                )
                flash("ورود دو مرحله‌ای غیرفعال شد.", "success")
        except accounts.AccountError as e:
            flash(str(e), "error")
        return redirect(url_for("admin.twofa"))
    row = g.conn.execute("SELECT totp_enabled FROM staff WHERE id=?", (g.staff["id"],)).fetchone()
    secret = accounts.totp_pending_secret(g.conn, cfg, g.staff["id"])
    return render_template("admin/twofa.html", enabled=bool(row["totp_enabled"]), secret=secret,
        uri=security.totp_uri(secret, g.staff["username"], cfg.BRAND) if secret else None,
                           grouped=(
                               " ".join(secret[i:i + 4] for i in range(0, len(secret), 4)) if secret else None
                           ),
                           required=g.staff["role"] in cfg.REQUIRE_2FA_ROLES)

__all__ = [name for name in globals() if not name.startswith('__')]
