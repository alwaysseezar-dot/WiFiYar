"""Small, dependency-free systemd notification helper.

Outside a systemd service (for example on Windows or in unit tests), notify()
is a harmless no-op. The worker uses WATCHDOG=1 messages so systemd can restart
it if the main loop stops making progress.
"""
import logging
import os
import socket

log = logging.getLogger("wifiyar.systemd")


def notify(message, environ=None):
    """Send one notification to systemd; return False when no notify socket exists."""
    env = os.environ if environ is None else environ
    address = env.get("NOTIFY_SOCKET")
    if not address or not isinstance(message, str) or not message:
        return False
    if address.startswith("@"):
        address = "\0" + address[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
            channel.sendto(message.encode("utf-8"), address)
        return True
    except (OSError, UnicodeError, ValueError) as exc:
        log.warning("systemd notification failed: %s", type(exc).__name__)
        return False
