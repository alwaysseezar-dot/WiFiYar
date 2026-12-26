"""Staff web panel (server-rendered). Every route declares its permission; roles never rely on hidden links."""
import re
import csv, io, json, uuid
from flask import Blueprint, g, render_template, request, redirect, url_for, flash, abort, Response
from .. import util, security, audit, rbac, health, backup, alerts, routers as routers_mod
from ..db import tx
from ..services import (
    withdrawals,
    accounts, credits, network, orders, plans, reports, ledger, shifts,
    wallet as wallet_svc, tab as tab_svc, reservations as resv,
)
from .. import settings as settings_mod
from ..sync import queue
from .auth import staff_page, public_page, client_ip, set_session
from .helpers import branch_scope
from . import wy

def _bs():
    """Branch id of the signed-in staff member; None means all branches."""
    return branch_scope(g.staff)

def _own_order(oid):
    """Load an order the staff member may see (own orders unless sales.view_all, own branch); 404
    otherwise."""
    o = g.conn.execute(
        "SELECT o.*,a.phone,a.name cname,s.name sname FROM orders o LEFT JOIN accounts a ON a.id=o.account_id LEFT JOIN staff s ON s.id=o.staff_id WHERE o.id=?",
        (oid,)
    ).fetchone()
    if (
        not o
        or (not rbac.can(g.staff["role"], "sales.view_all") and o["staff_id"] != g.staff["id"])
        or (_bs() is not None and o["branch_id"] != _bs())
    ):
        abort(404)
    return o

def _int(v, d=0):
    """int() that accepts thousands separators and returns `d` for anything unreadable."""
    try:
        return int(str(v).replace(",", "").strip() or d)
    except ValueError:
        return d

def _price_check_args(form):
    """Parse the preview form -> quote result (shared by /pricing and /price-check)."""
    if not form.get("resource"):
        return None
    resource = resv.resolve_resource(g.conn, form.get("resource"))
    if _bs() is not None and resource["branch_id"] not in (None, _bs()):
        raise resv.ResError("فضا در این شعبه پیدا نشد.")
    return resv.quote(
        g.conn,
        wy().cfg,
        resource["id"],
        f"{form.get('date')}T{form.get('time')}",
        hours=float(form.get("hours") or 1),
        people=_int(form.get("people"), 1)
    )

__all__ = [name for name in globals() if not name.startswith('__')]
