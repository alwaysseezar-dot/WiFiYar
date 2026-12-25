"""ADMIN routes: operations domain."""
from .admin import bp
from .admin_common import *

@bp.post("/staff/<int:sid>/2fa-reset")
@staff_page("staff.manage")
def staff_2fa_reset(sid):
    """Reset a staff member's two-step sign-in (needs staff.manage)."""
    target = g.conn.execute("SELECT branch_id FROM staff WHERE id=?", (sid,)).fetchone()
    if not target or (_bs() is not None and target["branch_id"] != _bs()):
        abort(404)
    accounts.totp_admin_reset(g.conn, sid)
    flash("ورود دو مرحله‌ای این کاربر بازنشانی شد.", "success")
    return redirect(url_for("admin.staff_page_view"))

# ---------------- infrastructure ----------------
def _router_for_branch(rid):
    """Fetch one router only when it belongs to the caller's branch."""
    router = g.conn.execute("SELECT * FROM routers WHERE id=?", (rid,)).fetchone()
    if not router or (_bs() is not None and router["branch_id"] != _bs()):
        abort(404)
    return router


@bp.route("/routers", methods=["GET", "POST"])
@staff_page("routers.view")
def routers_page():
    """List routers and register a new one (password stored encrypted, never shown again)."""
    if request.method == "POST":
        if not rbac.can(g.staff["role"], "routers.manage"):
            audit.log(g.conn, "access.denied", "route", "admin.routers_page", {"method": "POST"})
            abort(403)
        f = request.form
        try:
            raw_branch = f.get("branch_id")
            if raw_branch in (None, "") and _bs() is None:
                raise ValueError("branch_id is required for a global router")
            requested_branch = int(raw_branch or _bs())
            if _bs() is not None and requested_branch != _bs():
                abort(404)
            assigned_branch = _bs() if _bs() is not None else requested_branch
            with tx(g.conn):
                routers_mod.create_router(g.conn, wy().cfg, branch_id=assigned_branch, code=f["code"],
                    name=f["name"], host=f["host"], username=f["username"], password=f["password"],
                    port=int(f.get("port") or 8729), use_tls=f.get("use_tls") == "1",
                    tls_fingerprint=f.get("tls_fingerprint") or None, login_mode=f.get("login_mode", "api"))
            flash("روتر ثبت شد؛ رمز به‌صورت رمزنگاری‌شده فقط روی سرور نگهداری می‌شود.", "success")
        except (ValueError, TypeError, KeyError) as e:
            flash(f"ثبت نشد: {e}", "error")
        except Exception as e:
            flash("کد روتر تکراری است." if "UNIQUE" in str(e) else "خطا", "error")
        return redirect(url_for("admin.routers_page"))
    router_sql = "SELECT * FROM routers"
    router_params = []
    branch_sql = "SELECT * FROM branches"
    branch_params = []
    if _bs() is not None:
        router_sql += " WHERE branch_id=?"
        router_params.append(_bs())
        branch_sql += " WHERE id=?"
        branch_params.append(_bs())
    return render_template(
        "admin/routers.html",
        rows=[routers_mod.public_view(row) for row in g.conn.execute(router_sql, router_params)],
        branches=g.conn.execute(branch_sql, branch_params).fetchall()
    )

@bp.post("/routers/<int:rid>/test")
@staff_page("routers.manage")
def router_test(rid):
    """Try the API connection of one router and report the result as a flash message."""
    r = _router_for_branch(rid)
    try:
        a = wy().pool.get(r)
        res = a.system_resource()
        servers = a.hotspot_servers()
        if r["hotspot_server"] in servers:
            flash(
                f"اتصال موفق ✓  نسخه RouterOS: {res['version']} · مدل: {res['board']} · هات‌اسپات «{r['hotspot_server']}» پیدا شد.",
                "success"
            )
        else:
            flash(
                f"اتصال موفق است ولی هات‌اسپاتی به نام «{r['hotspot_server']}» روی روتر نیست. هات‌اسپات‌های موجود: {', '.join(servers) or 'هیچ'}",
                "error"
            )
    except Exception as e:
        wy().pool.drop(r)
        flash("اتصال برقرار نشد: " + str(e)[:200], "error")
    audit.log(g.conn, "router.tested", "router", rid)
    return redirect(url_for("admin.routers_page"))

@bp.post("/routers/<int:rid>/login-mode")
@staff_page("routers.manage")
def router_login_mode(rid):
    """Switch a router's login mode between 'api' and 'form' (audited)."""
    _router_for_branch(rid)
    mode = request.form.get("mode")
    if mode not in ("api", "form"):
        abort(400)
    with tx(g.conn):
        g.conn.execute("UPDATE routers SET login_mode=? WHERE id=?", (mode, rid))
        audit.log(g.conn, "router.login_mode_changed", "router", rid, {"mode": mode})
    flash("روش ورود تغییر کرد.", "success")
    return redirect(url_for("admin.routers_page"))

@bp.post("/routers/<int:rid>/login-origins")
@staff_page("routers.manage")
def router_login_origins(rid):
    """Save the list of login-page addresses (host or host:port, comma-separated, at most 8) of a router;
    an invalid list is rejected."""
    _router_for_branch(rid)
    raw = (request.form.get("origins") or "").strip().lower()
    items = [x.strip() for x in raw.split(",") if x.strip()]
    if (
        len(items) > 8
        or any(not re.fullmatch(r"(https?://)?[a-z0-9.\-]{1,100}(:\d{1,5})?", x) for x in items)
    ):
        flash("فهرست آدرس‌های ورود نامعتبر است (هاست یا هاست:پورت، با کاما، حداکثر ۸ مورد).", "error")
        return redirect(url_for("admin.routers_page"))
    with tx(g.conn):
        g.conn.execute("UPDATE routers SET login_origins=? WHERE id=?", (",".join(items), rid))
        audit.log(g.conn, "router.login_origins_changed", "router", rid, {"origins": items})
    flash("آدرس‌های ورود هات‌اسپات ثبت شد.", "success")
    return redirect(url_for("admin.routers_page"))

@bp.post("/branches")
@staff_page("routers.manage")
def branch_create():
    """Create a branch from a Latin code and a name."""
    if _bs() is not None:
        abort(403)
    code = request.form.get("code", "").strip().lower()
    name = request.form.get("name", "").strip()
    if not __import__("re").fullmatch(r"[a-z0-9\-]{2,32}", code) or not name:
        flash("کد شعبه (لاتین، بدون فاصله) و نام الزامی است.", "error")
    else:
        try:
            with tx(g.conn):
                cur = g.conn.execute(
                    "INSERT INTO branches(code,name,created_at) VALUES(?,?,?)", (code, name, util.iso())
                )
                audit.log(g.conn, "branch.created", "branch", cur.lastrowid, {"code": code, "name": name})
            flash("شعبه ساخته شد.", "success")
        except Exception as e:
            flash("این کد شعبه قبلاً وجود دارد." if "UNIQUE" in str(e) else "خطا", "error")
    return redirect(url_for("admin.routers_page"))

@bp.get("/health")
@staff_page("health.view")
def health_page():
    """Health page: the overall status and every component."""
    if _bs() is not None:
        abort(403)
    st, comps = health.overall(g.conn, wy().cfg)
    cfg = wy().cfg
    offsite = None
    if alerts.offsite_missing(cfg):
        offsite = {"text": alerts.offsite_text(cfg), "next_at": util.iso(alerts.offsite_next_at(g.conn))}
    return render_template("admin/health.html", st=st, comps=comps, offsite=offsite)

@bp.post("/health/offsite-snooze")
@staff_page("backup.manage")
def offsite_snooze():
    """Push the reminder about the missing outside copy of the backups one more day away; audited."""
    if _bs() is not None:
        abort(403)
    until = alerts.snooze_offsite(g.conn)
    audit.log(g.conn, "backup.offsite_snoozed", "backup", "offsite", {"until": util.iso(until)})
    flash("هشدار بعدی یک روز دیرتر می‌شود.", "success")
    return redirect(url_for("admin.health_page"))

@bp.get("/audit")
@staff_page("audit.view")
def audit_page():
    """Latest 300 audit rows, optionally filtered by action prefix, and whether the hash chain is intact."""
    if _bs() is not None:
        abort(403)
    q = "SELECT * FROM audit_log"
    p = []
    if request.args.get("action"):
        q += " WHERE action LIKE ?"
        p.append(request.args["action"] + "%")
    good, info = audit.verify_chain(g.conn)
    return render_template(
        "admin/audit.html", rows=g.conn.execute(q + " ORDER BY id DESC LIMIT 300", p).fetchall(), intact=good
    )

@bp.route("/staff", methods=["GET", "POST"])
@staff_page("staff.manage")
def staff_page_view():
    """List staff and create a user who must change the password at the first login."""
    if request.method == "POST":
        f = request.form
        try:
            with tx(g.conn):
                try:
                    requested_branch = (
                        int(f["branch_id"]) if f.get("branch_id") else None
                    )
                except (TypeError, ValueError):
                    abort(422)
                if _bs() is not None and requested_branch not in (None, _bs()):
                    abort(404)
                assigned_branch = _bs() if _bs() is not None else requested_branch
                sid = accounts.create_staff(
                    g.conn,
                    wy().cfg,
                    f.get("username", ""),
                    f.get("name", ""),
                    f.get("role", ""),
                    f.get("password", ""),
                    assigned_branch
                )
                audit.log(
                    g.conn,
                    "staff.created",
                    "staff",
                    sid,
                    {"role": f.get("role"), "username": f.get("username")}
                )
            flash("کاربر ساخته شد؛ در اولین ورود باید رمز را تغییر دهد.", "success")
        except accounts.AccountError as e:
            flash(str(e), "error")
        return redirect(url_for("admin.staff_page_view"))
    staff_sql = "SELECT * FROM staff"
    staff_params = []
    branch_sql = "SELECT * FROM branches"
    branch_params = []
    if _bs() is not None:
        staff_sql += " WHERE branch_id=?"
        staff_params.append(_bs())
        branch_sql += " WHERE id=?"
        branch_params.append(_bs())
    return render_template(
        "admin/staff.html",
        rows=g.conn.execute(staff_sql + " ORDER BY id", staff_params).fetchall(),
        branches=g.conn.execute(branch_sql, branch_params).fetchall()
    )

@bp.post("/staff/<int:sid>/active")
@staff_page("staff.manage")
def staff_toggle(sid):
    """Activate or deactivate a staff account; nobody can deactivate themselves."""
    if sid == g.staff["id"]:
        flash("نمی‌توانید خودتان را غیرفعال کنید.", "error")
    else:
        target = g.conn.execute("SELECT branch_id FROM staff WHERE id=?", (sid,)).fetchone()
        if not target or (_bs() is not None and target["branch_id"] != _bs()):
            abort(404)
        accounts.set_staff_active(
            g.conn, sid, request.form.get("active") == "1", branch_id=_bs()
        )
    return redirect(url_for("admin.staff_page_view"))

@bp.route("/backups", methods=["GET", "POST"])
@staff_page("backup.manage")
def backups_page():
    """List the backups; a POST makes a manual backup and writes an audit entry."""
    if _bs() is not None:
        abort(403)
    if request.method == "POST":
        info = backup.create(wy().cfg, "manual", g.conn)
        audit.log(g.conn, "backup.created", "backup", info["filename"], {"size": info["size"]})
        flash("پشتیبان ساخته شد: " + info["filename"], "success")
        return redirect(url_for("admin.backups_page"))
    return render_template("admin/backups.html", rows=backup.list_backups(wy().cfg))

@bp.get("/routers/<int:rid>/preflight")
@staff_page("routers.manage")
def router_preflight(rid):
    """Run the pre-flight checks against a router and show the verdict (audited)."""
    from .. import preflight
    r = _router_for_branch(rid)
    try:
        checks = preflight.run(wy().pool.get(r), r, wy().cfg)
    finally:
        wy().pool.drop(r)
    audit.log(g.conn, "router.preflight", "router", rid, {"verdict": preflight.verdict(checks)})
    return render_template("admin/preflight.html", r=r, checks=checks, verdict=preflight.verdict(checks))


# ================================================================== v5: tab (café), reservations, menu,
# resources, policies

__all__ = [name for name in globals() if not name.startswith('__')]
