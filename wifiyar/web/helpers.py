"""Shared helpers for public-facing web routes."""
from urllib.parse import urlsplit


def url_netloc(value):
    """The host[:port] part of a URL sent by a client; None when the URL cannot be parsed."""
    try:
        return urlsplit(value).netloc
    except ValueError:
        return None


def gateway_origin(cfg):
    """Return the validated HTTP(S) origin for the payment form target, or an empty string."""
    value = getattr(cfg, "ZARINPAL_STARTPAY_BASE", "")
    if not isinstance(value, str) or not value.strip():
        return ""

    try:
        parsed = urlsplit(value.strip())
        scheme = parsed.scheme.lower()
        host = parsed.hostname
        port = parsed.port
    except ValueError:
        return ""

    if (
        scheme not in ("http", "https")
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or port == 0
    ):
        return ""

    if ":" in host:
        host = f"[{host}]"
    else:
        try:
            host = host.encode("idna").decode("ascii").lower()
        except UnicodeError:
            return ""

    authority = f"{host}:{port}" if port is not None else host
    return f"{scheme}://{authority}"


def branch_scope(staff):
    """Return the staff member's branch id; None denotes access across all branches."""
    return staff["branch_id"]
