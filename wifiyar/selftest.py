"""Guided self-test:  python -m wifiyar.cli selftest [router_code] [--sections 0,1,2,3,4,5] [--auto] [--cleanup]

It checks this PC, the router and the portal, asks the person at the keyboard to do the physical steps (join the Wi-Fi, unplug a
cable, power-cycle the router ...), measures what happens, and writes ONE report (Markdown + JSON, secrets removed) that can be handed
over for troubleshooting.

Sections:  0 this PC / install   1 router + network   2 portal + customer login   3 connecting, limits, speed   4 failures   5 Alpha 7 website, public API and operations

Sections 3 and 4 use a throw-away hotspot user (zz_selftest_*) created directly on the router, so they NEVER touch the sales
database. The names do not start with the router's user prefix, so the running app ignores them. Everything is removed at the end
(or with --cleanup if a run was interrupted)."""
import json, os, platform, random, re, socket, subprocess, sys, time
from datetime import datetime
from urllib.parse import urlparse

from . import __version__, health, preflight, routers, security
from .routeros.api import RouterOSError, RouterOSTrap

TEST_PROFILE = "zz_selftest"
TEST_USERS = ("zz_selftest_u1", "zz_selftest_u2", "zz_selftest_u3")
ACTIVE_PREFIX = "zz_selftest"
# the test profile's speed limit, so the speed check has a known target
DOWN_KBPS, UP_KBPS = 2048, 1024
TAGS = {"ok": "[ OK ]", "warn": "[WARN]", "fail": "[FAIL]", "skip": "[SKIP]", "info": "[INFO]"}
SECTION_NAMES = {"0": "0. This PC and the installation", "1": "1. Router and network", "2": "2. Portal and customer login",
                 "3": "3. Connecting, limits and speed", "4": "4. Stability and failures",
                 "5": "5. Alpha 7 website, public API and operations"}

_SECRETS = [(re.compile(r"(?i)\b(password|passwd|secret|token|master_key|secret_key|api_key)(\s*[=:]\s*)\S+"), r"\1\2<hidden>"),
            (re.compile(r"[A-Za-z0-9+/_=-]{32,}"), "<hidden>")]

def redact(text):
    """Removes anything that looks like a password / key / long token before it is written to the report."""
    for rx, rep in _SECRETS:
        text = rx.sub(rep, text)
    return text

# ---------------------------------------------------------------- report
class Report:
    def __init__(self, outdir, meta):
        """Create the report folder and a timestamped base name; keep the meta data and start an empty step
        list."""
        os.makedirs(outdir, exist_ok=True)
        self.base = os.path.join(outdir, "selftest-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
        self.meta, self.steps = dict(meta), []

    def add(self, sid, title, status, detail="", hint="", section=""):
        """Record one step (secrets redacted, detail cut to 1500 characters) and print it; the hint is
        shown for failures and warnings."""
        s = {"id": sid, "section": section, "title": title, "status": status, "detail": redact(str(detail))[:1500],
             "hint": hint, "at": datetime.now().isoformat(timespec="seconds")}
        self.steps.append(s)
        print(
            f"{TAGS[status]} {title}" + (f" - {s['detail'][:300]}" if s["detail"] else "") + (
                f"\n        -> {hint}" if hint and status in ("fail", "warn") else ""
            )
        )
        # saved after EVERY step: a crash or a power-cycle never loses results
        self.save()
        return s

    def counts(self):
        """Number of steps per status."""
        c = {k: 0 for k in TAGS}
        for s in self.steps:
            c[s["status"]] += 1
        return c

    def save(self):
        """Write the report as a JSON file and a Markdown summary."""
        with open(self.base + ".json", "w", encoding="utf-8") as f:
            json.dump({"meta": self.meta, "steps": self.steps}, f, ensure_ascii=False, indent=1)
        c = self.counts()
        out = ["# WifiYar self-test report", ""]
        out += [f"- {k}: {redact(str(v))}" for k, v in self.meta.items()]
        out += ["", "**Summary:** " + ", ".join(f"{k.upper()} {n}" for k, n in c.items()), ""]
        sec = None
        for s in self.steps:
            if s["section"] != sec:
                sec = s["section"]
                out += ["", f"## {sec}", ""]
            out.append(
                f"- {TAGS[s['status']]} **{s['title']}**" + (f" - {s['detail']}" if s["detail"] else "")
            )
            if s["hint"] and s["status"] in ("fail", "warn"):
                out.append(f"  - hint: {s['hint']}")
        out += ["", "---", "Passwords, keys and tokens are removed from this file. Send it as is."]
        with open(self.base + ".md", "w", encoding="utf-8") as f:
            f.write("\n".join(out) + "\n")

# ---------------------------------------------------------------- default I/O (tests replace these)
def _flush():
    """Throws away keys typed ahead (extra Enters) so they cannot answer the NEXT question."""
    try:
        import msvcrt
        while msvcrt.kbhit():
            msvcrt.getwch()
    except ImportError:
        try:
            import termios
            termios.tcflush(sys.stdin, termios.TCIFLUSH)
        # best effort only: not a terminal, or no termios
        except Exception:
            pass

def _ask(prompt, valid="yns"):
    """Ask until the first letter of the answer is one of `valid`."""
    _flush()
    while True:
        a = input(f"{prompt} [{'/'.join(valid)}]: ").strip().lower()[:1]
        if a in valid:
            return a

def _text(prompt):
    """Ask for a line of text."""
    _flush()
    return input(prompt).strip()
def _pause(msg):
    """Show a message and wait for Enter."""
    _flush()
    input(msg + "  (press Enter) ")
def _tcp_open(host, port, timeout=3):
    """True when a TCP connection to host:port succeeds."""
    try:
        socket.create_connection((host, int(port)), timeout=timeout).close()
        return True
    except OSError:
        return False

def _ping(host):
    """Send one ping (Windows or Linux syntax) and report whether it answered."""
    nt = os.name == "nt"
    try:
        return subprocess.run(
            ["ping", "-n" if nt else "-c", "1", "-w" if nt else "-W", "2000" if nt else "2", host],
            capture_output=True,
            timeout=8
        ).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return None

def _local_ip_towards(host):
    """This machine's IP address on the route towards `host` (a UDP connect, nothing is sent)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect((host, 9))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return None

def _tls_check(host, port, timeout=6):
    """(True, expiry text) when the host presents a valid certificate for its name, else (False, reason)."""
    import socket, ssl
    try:
        with socket.create_connection((host, port), timeout=timeout) as raw:
            with ssl.create_default_context().wrap_socket(raw, server_hostname=host) as tls:
                return True, "valid until " + str(tls.getpeercert().get("notAfter"))
    except (OSError, ssl.SSLError) as e:
        return False, type(e).__name__ + ": " + str(e)[:120]


def _http_get(url, timeout=6):
    """GET a URL; returns (status, final URL, first 4000 characters), or (None, url, error text)."""
    import requests
    try:
        r = requests.get(url, timeout=timeout, allow_redirects=True)
        return r.status_code, r.url, r.text[:4000]
    except requests.RequestException as e:
        return None, url, str(e)[:200]

def _guest_isolated(rules, guest_if):
    """True when a BROAD forward-chain drop/reject for traffic from the guest interface towards an internal destination (an out-interface /
    interface list or a destination address) comes before any broad accept for the guests. A heuristic: other ways of isolating exist."""
    narrow = (
        "dst-port", "protocol", "connection-state", "src-address", "src-address-list", "src-mac-address"
    )
    dest = ("out-interface", "out-interface-list", "dst-address", "dst-address-list")
    for r in rules or []:
        if r.get("chain") != "forward" or r.get("disabled") == "true" or r.get("in-interface") != guest_if:
            continue
        if any(r.get(k) for k in narrow):
            continue
        if r.get("action") in ("drop", "reject") and any(r.get(k) for k in dest):
            return True
        if r.get("action") == "accept" and not any(r.get(k) for k in dest):
            return False      # everything from the guests is accepted before any drop is reached
    return False

class Ctx:
    """Everything a section needs; the I/O functions are injectable so the whole run can be tested against the fake router."""
    def __init__(self, cfg, conn, router, adapter, rep, interactive=True, **hooks):
        """Bundle the config, database, router, adapter and report with replaceable hooks (ask, text,
        pause, sleep, clock, tcp_open, ping) so tests can run without a person."""
        self.cfg, self.conn, self.router = cfg, conn, router
        self.adapter, self.rep, self.interactive = adapter, rep, interactive
        h = lambda k, d: hooks.get(k) or d
        self.ask, self.text, self.pause = h("ask", _ask), h("text", _text), h("pause", _pause)
        self.sleep, self.clock = h("sleep", time.sleep), h("clock", time.monotonic)
        self.tcp_open, self.ping = h("tcp_open", _tcp_open), h("ping", _ping)
        self.http_get, self.local_ip = h("http_get", _http_get), h("local_ip", _local_ip_towards)
        self.say = h("say", print)
        # VPS mode: this program runs on the server and reaches the router through the tunnel
        self.vps, self.tls_check = bool(hooks.get("vps")), h("tls_check", _tls_check)

    # ---- helpers
    def rows(self, path, query=None):
        """Run a router print command; returns (rows, None) or (None, error text)."""
        try:
            return (self.adapter._talk(path, query=query) if query else self.adapter._talk(path)), None
        except RouterOSError as e:
            return None, str(e)[:120]

    def wait(self, fn, timeout, interval=2.0):
        """Calls fn() until it is truthy. A router error counts as 'not yet'. Returns (value|None, seconds waited)."""
        t0 = self.clock()
        while True:
            try:
                v = fn()
            except (RouterOSError, OSError):
                v = None
            if v:
                return v, self.clock() - t0
            if self.clock() - t0 >= timeout:
                return None, self.clock() - t0
            self.sleep(interval)

    def manual(self, sid, section, title, question, hint=""):
        """A question for the person: y = as expected, n = problem (asks what they saw), s = skip."""
        if not self.interactive:
            return self.rep.add(sid, title, "skip", "manual step (non-interactive run)", section=section)
        a = self.ask(question)
        if a == "y":
            return self.rep.add(sid, title, "ok", "confirmed by you", section=section)
        if a == "s":
            return self.rep.add(sid, title, "skip", "skipped by you", section=section)
        return self.rep.add(
            sid,
            title,
            "fail",
            "you reported a problem: " + (
                self.text("What did you see? One line (Enter to skip): ") or "no details"
            ),
            hint,
            section
        )

    def instruct(self, *lines):
        """Print instruction lines for the person running the test."""
        self.say("")
        for l in lines:
            self.say("  >> " + l)

    def guest_prefix(self):
        """Address prefix of the guest network (from the bridge-guest interface), such as '192.168.20.', or
        None."""
        rows, _ = self.rows("/ip/address/print")
        for r in rows or []:
            if r.get("interface") == "bridge-guest" and "/" in r.get("address", ""):
                return r["address"].rsplit(".", 1)[0] + "."
        return None

    def hosts(self):
        """Usable hotspot hosts: not bypassed, with an address and a MAC."""
        rows, _ = self.rows("/ip/hotspot/host/print")
        out = []
        pre = self.guest_prefix()
        for r in rows or []:
            if r.get("bypassed") == "true" or not r.get("address") or not r.get("mac-address"):
                continue
            if r.get("server") and r["server"] != self.router["hotspot_server"]:
                continue
            out.append(
                {
                    "mac": r["mac-address"].upper(),
                    "ip": r["address"],
                    "authorized": r.get("authorized") == "true",
                    "foreign": bool(pre) and not r["address"].startswith(pre)
                }
            )
        return out

def _portal(cfg):
    """Host and port of PUBLIC_BASE_URL."""
    u = urlparse(cfg.PUBLIC_BASE_URL)
    return u.hostname or "", u.port or (443 if u.scheme == "https" else 80)

# ================================================================ 0. this PC
def sec0(ctx):
    """Section 0: checks on this computer (Python, configuration and the like) before touching the router."""
    S, rep, cfg = SECTION_NAMES["0"], ctx.rep, ctx.cfg
    rep.add(
        "py",
        "Python version",
        "ok" if sys.version_info >= (3, 11) else "warn",
        f"{platform.python_version()} on {platform.platform()}",
        "Install Python 3.11 or newer.",
        S
    )
    rep.add("ver", "WifiYar version", "info", __version__, section=S)
    for name in ("MASTER_KEY", "SECRET_KEY"):
        ok = bool(getattr(cfg, name, None))
        rep.add("env_" + name.lower(), f"{name} is set", "ok" if ok else "fail", "present (value not shown)" if ok else "missing",
                "Run Setup-WifiYar.bat, or copy the .env file from the old PC. Without the same MASTER_KEY the router password cannot be read.", S)
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(cfg.TIMEZONE)
        rep.add("tz", "Time-zone database", "ok", cfg.TIMEZONE, section=S)
    # ZoneInfoNotFoundError / missing tzdata: no need to guess the exact type
    except Exception as e:
        rep.add(
            "tz",
            "Time-zone database",
            "fail",
            f"{cfg.TIMEZONE}: {type(e).__name__}",
            "Run: .venv\\Scripts\\python -m pip install tzdata   (Windows has no time-zone database; reservations and reports need it).",
            S
        )
    st, d = health.check_database(ctx.conn, cfg)
    rep.add(
        "db", "Database", "ok" if st == "ok" else "fail", f"{st} {d}", "Run: python -m wifiyar.cli migrate", S
    )
    host, port = _portal(cfg)
    if ctx.vps:
        _sec0_vps(ctx, host, port)
    elif "example.com" in host or host in ("", "localhost", "127.0.0.1"):
        rep.add(
            "base_url",
            "PUBLIC_BASE_URL",
            "fail",
            cfg.PUBLIC_BASE_URL,
            "Phones cannot open this address. Set PUBLIC_BASE_URL to this PC's LAN IP (Setup-Router does it).",
            S
        )
    else:
        mine = ctx.local_ip(ctx.router["host"])
        same = mine is None or mine == host
        rep.add("base_url", "PUBLIC_BASE_URL points to this PC", "ok" if same else "warn", f"{cfg.PUBLIC_BASE_URL} (this PC talks to the router from {mine})",
                "If this PC's IP changed, run Setup-Router.bat again (or give the PC a fixed IP).", S)
    up = ctx.tcp_open(host, port)
    rep.add(
        "app_running",
        "Web app answers on its port",
        "ok" if up else "info",
        f"{host}:{port} " + (
            "is open" if up else "is closed - start it with Start-Web.ps1 -Lan before section 2"
        ),
        section=S
    )
    r = ctx.router
    rep.add(
        "router_row",
        "Router registered in the database",
        "info",
        {
            k: r[k] for k in (
                "code", "host", "port", "use_tls", "hotspot_server", "user_prefix", "login_mode"
            ) if k in r.keys()
        },
        section=S
    )
    p = ctx.ping(r["host"])
    rep.add(
        "ping",
        "Ping the router",
        "ok" if p else "warn",
        f"{r['host']}: {'reply' if p else 'no reply' if p is False else 'ping not available'}",
        "Cable to ether2-ether5? Router at 192.168.88.1?",
        S
    )
    ok = ctx.tcp_open(r["host"], r["port"])
    rep.add(
        "api_port",
        "Router API port reachable",
        "ok" if ok else "fail",
        f"{r['host']}:{r['port']}",
        "RouterOS: IP > Services > api must be enabled, and its allowed address must be this PC (Setup-Router.bat does it).",
        S
    )

def _sec0_vps(ctx, host, port):
    """Section 0 on the VPS: the address must be a real https name with a valid certificate, the backups must
    leave the server, and SECRET_KEY must be the one the tokens were sold with."""
    S, rep, cfg = SECTION_NAMES["0"], ctx.rep, ctx.cfg
    https = urlparse(cfg.PUBLIC_BASE_URL).scheme == "https"
    real = not ("example.com" in host or host in ("", "localhost", "127.0.0.1"))
    rep.add("base_url", "PUBLIC_BASE_URL is a real https address", "ok" if https and real else "fail",
            cfg.PUBLIC_BASE_URL, "Set PUBLIC_BASE_URL=https://your-domain in .env (the install script asks for it).", S)
    if https and real:
        ok, d = ctx.tls_check(host, port)
        rep.add("tls", "HTTPS certificate is valid", "ok" if ok else "fail", d,
                "Run certbot again, and check the domain points to this server.", S)
    rep.add("offsite", "Backups are copied outside this server",
            "ok" if (cfg.BACKUP_COPY_DIR or cfg.BACKUP_COPY_CMD) else "warn",
            "BACKUP_COPY_DIR / BACKUP_COPY_CMD " + ("set" if (cfg.BACKUP_COPY_DIR or cfg.BACKUP_COPY_CMD) else "not set"),
            "Without it the backups die with the server's disk.", S)
    st, d = security.check_key_fingerprint(ctx.conn, cfg.SECRET_KEY)
    rep.add("secret_key", "SECRET_KEY is the one used so far", "ok" if st == "ok" else "warn", str(d or "same key"),
            "Restore the old key from the backup of .env; if the change was on purpose, tell customers their unused tokens must be reissued and run: python -m wifiyar.cli accept-key --yes", S)


# ================================================================ 1. router + network
def _ver(s):
    """'major.minor' of a version string as a tuple, or None."""
    m = re.match(r"(\d+)\.(\d+)", s or "")
    return (int(m.group(1)), int(m.group(2))) if m else None

def _ssids(ctx):
    """SSIDs found in the router's Wi-Fi configuration (wifi and wireless packages)."""
    found = set()
    for path in ("/interface/wifi/print", "/interface/wifi/configuration/print", "/interface/wireless/print"):
        rows, _ = ctx.rows(path)
        for row in rows or []:
            for k, v in row.items():
                if "ssid" in k.lower() and v:
                    found.add(v)
    return found

def _is_hap_ax3(board):
    """Identify the hAP ax³ without classifying other AX models as this specific target."""
    value = re.sub(r"\s+", "", str(board or "")).lower()
    return (
        "hapax3" in value or "hapax³" in value or "hapax^3" in value
        or "c53uig+5hpaxd2hpaxd" in value
    )


def _routeros_update_install(text):
    """Find RouterOS package install/download or staged auto-package/reboot commands."""
    value = str(text or "").lower().replace("\\", "/")
    value = re.sub(r"\s+", " ", value)
    package_action = re.search(
        r"(?:/system\s+package\s+update\s+(?:install|download)|"
        r"/system/package/update/(?:install|download)|"
        r"system\s+package\s+update\s+(?:install|download)|"
        r"system/package/update/(?:install|download))\b",
        value
    )
    staged_package = (
        re.search(r"\.auto\.npk\b", value)
        and re.search(r"(?:/tool\s+fetch|/tool/fetch|/file\s+copy|/file/copy|dst-path|copy-from)", value)
    )
    return bool(package_action or staged_package)


def _row_enabled(row):
    """RouterOS print rows commonly expose disabled; absent means enabled."""
    if str(row.get("disabled", "false")).lower() in ("true", "yes", "1"):
        return False
    return str(row.get("enabled", "true")).lower() not in ("false", "no", "0")


def _read_optional_menu(ctx, path):
    """Return (rows, unavailable, error); unsupported RouterOS menus are not read failures."""
    rows, error = ctx.rows(path)
    if rows is not None:
        return rows, False, None
    if re.search(r"(?i)(no such command|unknown command|bad command name)", str(error or "")):
        return [], True, None
    return None, False, error or "read failed"


def _check_routeros_update_policy(ctx, res, files, files_error, section):
    """Read-only policy checks. This function never checks for, downloads, installs or schedules updates."""
    rep = ctx.rep
    details, issues, unverified = [], [], []

    # The channel only determines which builds are offered; it does not itself install updates.
    update_rows, _, update_error = _read_optional_menu(ctx, "/system/package/update/print")
    if update_rows:
        update = update_rows[0]
        channel = str(update.get("channel", "")).lower()
        mode = str(update.get("mode", "")).lower()
        certificate = str(update.get("check-certificate", "")).lower()
        details.append(
            f"channel={channel or '?'}; mode={mode or '?'}; check-certificate={certificate or '?'}"
        )
        missing = [name for name, value in (
            ("channel", channel), ("mode", mode), ("check-certificate", certificate)
        ) if not value]
        wrong = []
        if channel and channel != "stable":
            wrong.append("channel is not stable")
        if mode and mode != "https":
            wrong.append("update transport is not HTTPS")
        if certificate and certificate not in ("yes", "yes-with-crl"):
            wrong.append("update certificate checking is disabled")
        if wrong:
            rep.add(
                "ros_update_channel", "RouterOS update source is Stable with HTTPS verification", "warn",
                "; ".join(wrong) + ("; missing: " + ", ".join(missing) if missing else ""),
                "In Winbox: System > Packages > Check For Updates. Select Stable, HTTPS and certificate checking. "
                "This selects the update source; it does not install updates.",
                section
            )
        elif missing:
            rep.add(
                "ros_update_channel", "RouterOS update source is Stable with HTTPS verification", "warn",
                "Could not verify: " + ", ".join(missing),
                "Inspect /system/package/update/print in Winbox; the self-test will not change these settings.",
                section
            )
        else:
            rep.add(
                "ros_update_channel", "RouterOS update source is Stable with HTTPS verification", "ok",
                "; ".join(details), section=section
            )
    else:
        rep.add(
            "ros_update_channel", "RouterOS update source is Stable with HTTPS verification", "warn",
            update_error or "update settings were not returned",
            "Inspect System > Packages > Check For Updates and confirm channel=stable, mode=https, "
            "check-certificate=yes. No update check or installation was started.",
            section
        )

    # Resolve inline scripts and script names used by active schedulers/monitors. Never put
    # source text in reports.
    script_rows, _, script_error = _read_optional_menu(ctx, "/system/script/print")
    if script_rows is None:
        unverified.append("system scripts")
        scripts = {}
    else:
        scripts = {
            str(row.get("name", "")).lower(): str(row.get("source", ""))
            for row in script_rows if row.get("name") and _row_enabled(row)
        }

    def sources_for(event, seen=None):
        """Resolve an event and its nested script references without exposing source text in reports."""
        source = str(event or "")
        visited = set(seen or ())
        found = [source]
        for name, body in scripts.items():
            if name and name not in visited and re.search(
                r"(?i)(?<![a-z0-9_-])" + re.escape(name) + r"(?![a-z0-9_-])", source
            ):
                found.extend(sources_for(body, visited | {name}))
        return found

    schedulers, _, err = _read_optional_menu(ctx, "/system/scheduler/print")
    if schedulers is None:
        unverified.append("scheduler")
    else:
        for row in schedulers:
            if _row_enabled(row):
                event = row.get("on-event", "")
                if any(_routeros_update_install(source) for source in sources_for(event)):
                    issues.append("scheduler:" + str(row.get("name") or row.get(".id") or "unnamed"))

    netwatch, _, err = _read_optional_menu(ctx, "/tool/netwatch/print")
    if netwatch is None:
        unverified.append("Netwatch")
    else:
        for row in netwatch:
            if _row_enabled(row):
                events = (row.get("up-script", ""), row.get("down-script", ""))
                if any(_routeros_update_install(src) for event in events for src in sources_for(event)):
                    issues.append(
                        "netwatch:" + str(row.get("host") or row.get("name") or row.get(".id") or "unnamed")
                    )

    monitors, _, err = _read_optional_menu(ctx, "/tool/traffic-monitor/print")
    if monitors is None:
        unverified.append("traffic monitor")
    else:
        for row in monitors:
            if _row_enabled(row) and any(
                _routeros_update_install(src) for src in sources_for(row.get("on-event", ""))
            ):
                issues.append("traffic-monitor:" + str(row.get("name") or row.get(".id") or "unnamed"))

    # CMR may be absent on an older release. If a client is enabled, its remote controller can
    # influence upgrades; this router cannot prove what rules exist on that controller.
    cmr_client, _, cmr_client_error = _read_optional_menu(ctx, "/cmr/client/print")
    remote_cmr = bool(cmr_client and any(_row_enabled(row) for row in cmr_client))
    if cmr_client is None:
        unverified.append("CMR client")
    cmr_rules, _, cmr_rules_error = _read_optional_menu(ctx, "/cmr/upgrade/print")
    if cmr_rules is None:
        unverified.append("CMR upgrade rules")
    else:
        for row in cmr_rules:
            schedule = str(row.get("schedule-time", "")).strip().lower()
            if _row_enabled(row) and schedule not in ("", "none", "never", "disabled", "no"):
                issues.append("CMR upgrade rule:" + str(row.get("name") or row.get(".id") or "unnamed"))

    cmr_jobs, _, cmr_jobs_error = _read_optional_menu(ctx, "/cmr/upgrade/job/print")
    if cmr_jobs is None:
        unverified.append("CMR upgrade jobs")
    else:
        active_job_states = (
            "scheduled", "queued", "queued (busy)", "waiting devices", "waiting for devices", "version check", "processing"
        )
        for row in cmr_jobs:
            state = str(row.get("state", "")).strip().lower()
            if _row_enabled(row) and state in active_job_states:
                issues.append("active CMR upgrade job:" + str(row.get("name") or row.get(".id") or state))

    cmr_server, _, cmr_server_error = _read_optional_menu(ctx, "/cmr/print")
    if cmr_server is None:
        unverified.append("CMR server")
    elif any(_row_enabled(row) for row in cmr_server) and not remote_cmr:
        details.append("CMR server enabled (review management scope)")

    if files is None:
        unverified.append("router files")
    else:
        auto_packages = [
            str(row.get("name") or row.get("filename") or "")
            for row in files
            if str(row.get("name") or row.get("filename") or "").lower().endswith(".auto.npk")
        ]
        if auto_packages:
            issues.extend("auto package:" + name for name in auto_packages)

    rb_settings, _, rb_settings_error = _read_optional_menu(
        ctx, "/system/routerboard/settings/print"
    )
    if rb_settings is None:
        unverified.append("RouterBOOT settings")
    else:
        for row in rb_settings:
            value = str(row.get("auto-upgrade", "no")).lower()
            if value in ("yes", "true", "1", "enabled"):
                issues.append("RouterBOOT automatic firmware upgrade")

    if issues:
        status = "fail"
        detail = "Automatic install mechanism(s) found: " + ", ".join(issues)
        hint = (
            "Do not rely on this router until the automatic upgrade mechanism has been reviewed and disabled. "
            "Inspect the named Scheduler/Netwatch/traffic-monitor/CMR entries, remove only the unintended install action, "
            "and delete any .auto.npk package after safely retaining it off-router if needed. "
            "Also set RouterBOARD auto-upgrade=no. See docs/ROUTEROS_UPDATE_POLICY_FA.md."
        )
    elif unverified:
        status = "warn"
        detail = "Could not fully verify: " + ", ".join(sorted(set(unverified)))
        hint = (
            "Use a RouterOS administrator with read permission for the listed menus, then run the self-test again. "
            "A WARN is not proof that automatic upgrades are disabled."
        )
    elif remote_cmr:
        status = "warn"
        detail = "CMR client is enabled; an external controller may manage upgrades outside this router's visible scheduler."
        hint = "Review the CMR controller and its upgrade policy, or disable CMR client management if it is not required."
    else:
        status = "ok"
        detail = (
            "No recognised package-update automation or .auto.npk file found in the inspected local configuration; "
            "RouterBOARD auto-upgrade is off. This static scan is a heuristic, not proof against dynamic scripts or external controllers."
        )
        hint = ""
    rep.add(
        "ros_auto_updates", "No recognised unattended RouterOS or RouterBOOT upgrade action found",
        status, detail, hint, section
    )

    rb_rows, _, rb_error = _read_optional_menu(ctx, "/system/routerboard/print")
    if rb_rows:
        current = str(rb_rows[0].get("current-firmware", "")).strip()
        available = str(rb_rows[0].get("upgrade-firmware", "")).strip()
        if current and available:
            same = current == available
            rep.add(
                "routerboot", "RouterBOOT firmware is current", "ok" if same else "warn",
                f"current-firmware={current}; upgrade-firmware={available}",
                "" if same else (
                    "Review this only during a planned maintenance window. If the RouterOS update has completed and "
                    "the vendor recommends it, run /system/routerboard/upgrade then reboot. Never run it from self-test."
                ),
                section
            )
        else:
            rep.add(
                "routerboot", "RouterBOOT firmware is current", "warn",
                f"current-firmware={current or '?'}; upgrade-firmware={available or '?'}",
                "Open System > RouterBOARD and inspect the firmware versions manually.", section
            )
    else:
        rep.add(
            "routerboot", "RouterBOOT firmware is current", "warn",
            rb_error or "RouterBOARD firmware fields were not returned",
            "Open System > RouterBOARD and inspect Current Firmware and Upgrade Firmware.", section
        )


def sec1(ctx):
    """Section 1: router readiness through the pre-flight checks (API, encryption, hotspot, rights, login,
    walled garden)."""
    S, rep, ad, cfg, r = SECTION_NAMES["1"], ctx.rep, ctx.adapter, ctx.cfg, ctx.router
    checks = preflight.run(ad, r, cfg)
    titles = {"connect": "API connection", "tls": "API encryption", "hotspot": "Hotspot server", "rights": "API user can create/delete hotspot users",
              "login": "Automatic login through the API",
              "walled": "Walled garden for the portal",
              "walled_pay": "Walled garden for the payment gateway"}
    for c in checks:
        plain = c["id"] == "tls" and not r["use_tls"]
        rep.add("pf_" + c["id"], titles.get(c["id"], c["title"]), "warn" if plain else c["status"], c["detail"],
                "RouterOS (6.43 and newer) sends the API password in clear text over a plain API. Fine for a cabled test setup or inside the WireGuard tunnel; "
                "for the real cafe use the VPS flow (api-ssl with a pinned certificate)." if plain else c["hint"], S)
    if any(c["id"] == "connect" and c["status"] == "fail" for c in checks):
        return rep.add(
            "s1_abort",
            "Router not reachable - the rest of section 1 is skipped",
            "fail",
            "",
            "Fix the API connection first.",
            S
        )
    res = ad.system_resource()
    v = _ver(res["version"])
    ax3 = _is_hap_ax3(res.get("board"))
    ax3_ok = bool(v and v >= (7, 13))
    ros_detail = f"{res['version']} on {res['board']}, up {res['uptime_s']} s"
    if ax3:
        ros_status = "ok" if ax3_ok else "fail"
        ros_hint = "" if ax3_ok else (
            "The current hAP ax³ Setup-Network wizard requires the /interface/wifi menu (RouterOS 7.13+). "
            "Upgrade deliberately using docs/ROUTEROS_UPDATE_POLICY_FA.md; do not use a Testing/Development release."
        )
    else:
        ros_status = "ok" if v and v >= (7, 13) else "info"
        ros_hint = "" if v and v >= (7, 13) else (
            "This router is below the hAP ax³ wizard baseline. Confirm support for this different model and its Wi-Fi package."
        )
    if re.search(r"(?i)(?:rc|beta|alpha|testing|development)", str(res.get("version") or "")):
        ros_status = "fail"
        ros_hint = "A prerelease/testing build is installed. Production policy requires a Stable release."
    rep.add("ros", "RouterOS version and hAP ax³ provisioning baseline", ros_status, ros_detail, ros_hint, S)
    # bridges / ports
    br, e = ctx.rows("/interface/bridge/print")
    ports, e2 = ctx.rows("/interface/bridge/port/print")
    if br is None or ports is None:
        rep.add("bridges", "Bridges", "warn", e or e2, "Could not read the bridge list.", S)
    else:
        names = {b.get("name") for b in br}
        guest = [p.get("interface") for p in ports if p.get("bridge") == "bridge-guest"]
        wired = [i for i in guest if i and i.startswith("ether")]
        rep.add(
            "bridge_guest",
            "bridge-guest exists and has Wi-Fi ports",
            "ok" if "bridge-guest" in names and guest else "fail",
            f"bridges {sorted(n for n in names if n)}; guest ports {guest}",
            "Run Setup-Network.bat (on a freshly reset router).",
            S
        )
        rep.add(
            "bridge_wired",
            "No cabled port is inside bridge-guest",
            "ok" if not wired else "fail",
            f"{wired}" if wired else "",
            "PCs plugged into ether2-5 must stay on the main bridge.",
            S
        )
    ss = _ssids(ctx)
    default = sorted(s for s in ss if s.lower().startswith("mikrotik-"))
    rep.add(
        "ssids",
        "Wi-Fi names",
        "warn" if not ss else "fail" if default else "ok",
        f"found {sorted(ss)}" if ss else "could not read the SSIDs on this RouterOS",
        "Names still starting with MikroTik- mean the network script did not finish." if default else "",
        S
    )
    if ax3:
        wifi_rows, wifi_error = ctx.rows("/interface/wifi/print")
        package_rows, package_error = ctx.rows("/system/package/print")
        if wifi_rows is None or package_rows is None:
            detail = "Wi-Fi interfaces: " + str(
                wifi_error or "readable"
            ) + "; packages: " + str(package_error or "readable")
            status = "warn"
            hint = "Check read permissions and confirm wifi-qcom plus both hAP ax³ radios are present in Winbox."
        else:
            wifi_ids = {
                str(row.get("default-name") or row.get("name") or "").lower()
                for row in wifi_rows
            }
            has_radios = {"wifi1", "wifi2"}.issubset(wifi_ids)
            has_wifi_qcom = any(
                str(row.get("name", "")).lower() == "wifi-qcom"
                and _row_enabled(row)
                for row in package_rows
            )
            if not has_wifi_qcom:
                status, hint = "fail", "Install/enable the matching wifi-qcom package for this hAP ax³ and RouterOS build, then reboot and rerun self-test."
            elif not wifi_rows or not has_radios:
                status, hint = "fail", "The hAP ax³ Wi-Fi radios wifi1 and wifi2 were not both found. Check the Wi-Fi package and radio configuration."
            else:
                status, hint = "ok", ""
            detail = f"wifi-qcom={'present' if has_wifi_qcom else 'missing'}; radio identifiers={sorted(wifi_ids)}"
        rep.add("ax3_wifi", "hAP ax³ Wi-Fi package and radios are present", status, detail, hint, S)
    hs, e = ctx.rows("/ip/hotspot/print")
    mine = [h for h in hs or [] if h.get("name") == r["hotspot_server"]]
    rep.add("hs_iface", "Hotspot runs on bridge-guest and is enabled",
        "ok" if mine and mine[0].get("interface") == "bridge-guest" and mine[0].get("disabled") != "true"
        else "fail" if hs is not None else "warn",
            str({k: mine[0].get(k) for k in ("name", "interface", "profile", "disabled")})
            if mine else (e or "not found"),
            "IP > Hotspot > Hotspot Setup on bridge-guest (or re-run Setup-Network).", S)
    dh, e = ctx.rows("/ip/dhcp-server/print")
    rep.add(
        "dhcp_guest",
        "DHCP server on bridge-guest",
        "warn" if dh is None else "ok" if any(d.get("interface") == "bridge-guest" for d in dh) else "fail",
        e or "",
        "Guests cannot get an address without it.",
        S
    )
    nat, e = ctx.rows("/ip/firewall/nat/print")
    rep.add(
        "nat",
        "NAT masquerade rule",
        "warn" if nat is None else "ok" if any(
            n.get("action") == "masquerade" and n.get("disabled") != "true" for n in nat
        ) else "fail",
        e or "",
        "Without it nobody reaches the internet.",
        S
    )
    flt, e = ctx.rows("/ip/firewall/filter/print")
    guest_if = (mine[0].get("interface") if mine else "") or "bridge-guest"
    rep.add(
        "guest_isolation",
        "Guests cannot reach the cafe's own network (POS, printer, cameras)",
        "warn" if flt is None else "ok" if _guest_isolated(flt, guest_if) else "warn",
        e or ("" if flt is not None and _guest_isolated(flt, guest_if) else f"no forward-chain drop rule found for traffic coming in from {guest_if}"),
        f"Add a rule that drops traffic from {guest_if} to the internal network, ABOVE the accept rules, and let the guests reach only the portal (see mikrotik/wifiyar-setup.rsc, section 6). "
        f"Then test it from a guest phone: open http://<router LAN address>:8291 and the address of a LAN device; neither may answer. "
        "If you isolate the guests in some other way this warning can be ignored.",
        S
    )
    try:
        rules = ad.fasttrack_rules()
        e = None
    except RouterOSError as exc:
        rules, e = None, str(exc)[:120]
    bad = [x for x in rules or [] if not x["safe"]]
    if (
        bad
        and ctx.interactive
        and ctx.ask(
            "FastTrack still bypasses the hotspot speed limits. Make it skip the GUEST Wi-Fi now? (staff / cabled traffic stays fast-tracked)",
            "yn"
        ) == "y"
    ):
        try:
            changed, manual = ad.exclude_guest_from_fasttrack()
            rules = ad.fasttrack_rules()
            bad = [x for x in rules if not x["safe"]]
            e = f"changed {len(changed)} rule(s)" + (
                f"; {len(manual)} rule(s) have their own interface conditions - check them by hand" if manual else ""
            )
        except RouterOSError as exc:
            e = "could not change it: " + str(exc)[:100]
    rep.add("fasttrack", "FastTrack does not bypass the speed limits",
        "info" if rules is None else "warn" if bad else "ok",
        e or (f"{len(bad)} FastTrack rule(s) cover the guest Wi-Fi" if bad else ""),
            "Hotspot speed limits do not apply to FastTracked traffic. Fix: python -m wifiyar.cli router-fasttrack <router_code> --apply   (or Setup-Router.bat does it). Then repeat the speed test.", S)
    wan, e = ctx.rows("/interface/print", ["name=ether1"])
    dc, e2 = ctx.rows("/ip/dhcp-client/print")
    run = bool(wan) and wan[0].get("running") == "true"
    rep.add(
        "wan",
        "ether1 (internet cable) is connected",
        "warn" if wan is None else "ok" if run else "fail",
        e or "",
        "Plug the home modem LAN port into ether1.",
        S
    )
    if dc:
        rep.add(
            "wan_ip",
            "ether1 got an address from the modem",
            "ok" if any(d.get("status") == "bound" for d in dc) else "fail",
            str([(d.get("interface"), d.get("status"), d.get("address")) for d in dc]),
            "Modem DHCP off, or a different subnet clash?",
            S
        )
    st, d = health.check_internet(cfg)
    rep.add(
        "internet",
        "Internet reachable from this PC",
        "ok" if st == "ok" else "warn" if not cfg.INTERNET_PROBES else "fail",
        d,
        "Modem has no internet, or a router rule blocks this PC.",
        S
    )
    files, e = ctx.rows("/file/print")
    _check_routeros_update_policy(ctx, res, files, e, S)
    for name in ("hotspot/login.html", "hotspot/alogin.html"):
        f = next((x for x in files or [] if x.get("name") == name), None)
        if files is None:
            rep.add("file_" + name.split("/")[1], f"{name} on the router", "warn", e, "", S)
        elif f is None:
            rep.add(
                "file_" + name.split("/")[1],
                f"{name} on the router",
                "fail",
                "missing",
                "Drag the generated login.html and alogin.html from router-files into the hotspot folder (not the ones in the mikrotik folder).",
                S
            )
        elif "example.com" in (f.get("contents") or ""):
            rep.add(
                "file_" + name.split("/")[1],
                f"{name} on the router",
                "fail",
                "still contains portal.example.com",
                "These are the TEMPLATE files. Use the ones Setup-Router.bat generated in router-files.",
                S
            )
        else:
            rep.add(
                "file_" + name.split("/")[1],
                f"{name} on the router",
                "ok" if f.get("contents") else "info",
                "present" + (
                    "" if f.get(
                        "contents"
                    ) else " (content not readable through the API: open it in Winbox and check the address)"
                ),
                section=S
            )
    ctx.manual(
        "m_wifi_names",
        S,
        "Both Wi-Fi networks are visible",
        "Do you see the guest AND the staff Wi-Fi with the names listed above (and no MikroTik-xxxx)?",
        "Re-run Setup-Network on a reset router."
    )

# ================================================================ 2. portal + customer login
def sec2(ctx):
    """Section 2: the portal address is reachable from here and serves its pages."""
    S, rep, cfg = SECTION_NAMES["2"], ctx.rep, ctx.cfg
    base = cfg.PUBLIC_BASE_URL
    host, port = _portal(cfg)
    if not ctx.tcp_open(host, port):
        return rep.add(
            "portal_down",
            "Portal is not running",
            "fail",
            f"{host}:{port} refused the connection",
            "Start it: ./windows/Start-Web.ps1 -Lan   (and the worker: Start-Worker.ps1), then run section 2 again.",
            S
        )
    for sid, path, want in (
        ("portal", "/portal/", 200), ("admin", "/admin/login", 403 if ctx.vps else 200), ("health", "/health", None)
    ):
        code, final, body = ctx.http_get(base + path)
        ok = code == want if want else code is not None
        if ctx.vps and sid == "admin" and code == 200:
            # from the server itself the panel should be closed; open means the address list does not apply
            rep.add("http_admin", f"GET {path}", "warn", "HTTP 200: the panel answers this address",
                    "Check ADMIN_ALLOW / the nginx allow list: only localhost, the WireGuard network and an address guests cannot use may open /admin (never the cafe's own public IP).", S)
            continue
        rep.add(
            "http_" + sid,
            f"GET {path}",
            "ok" if ok else "fail",
            f"HTTP {code}" + ("" if ok else f" {body[:120]}") + ("" if sid != "health" else f" {body[:200]}"),
            "Open it in a browser on this PC and read the error page / the console of the web app.",
            S
        )
    minlen = getattr(cfg, "CUSTOMER_MIN_PASSWORD", 8)
    weak, strong = security.password_problem("password", minlen), security.password_problem(
        "correct-horse-battery-staple", minlen, getattr(cfg, "CUSTOMER_MAX_PASSWORD", 128)
    )
    rep.add(
        "pw_policy",
        "Password rules",
        "ok" if weak and not strong else "fail",
        f"'password' -> {'refused' if weak else 'ACCEPTED'}; passphrase -> {'accepted' if not strong else 'REFUSED'}",
        "",
        S
    )
    ctx.instruct("Use your PHONE for the next questions. Join the GUEST Wi-Fi.")
    ctx.manual(
        "m_login_page",
        S,
        "Login page opens by itself on the guest Wi-Fi",
        "Did the portal/login page open automatically (or after opening any http:// site)?",
        "Check alogin.html/login.html on the router and the walled garden (section 1)."
    )
    ctx.manual(
        "m_weak_pw",
        S,
        "Account with a weak password is refused",
        "Create an account with password 'password'. Was it REFUSED ('too simple')?",
        ""
    )
    ctx.manual(
        "m_strong_pw",
        S,
        "Account with a normal password works",
        "Create an account with a normal password (for example Test2026ab). Was it created and could you log in and see the account page?",
        ""
    )
    ctx.manual(
        "m_lockout",
        S,
        "Login throttling after repeated wrong passwords (optional)",
        "Enter a wrong password many times in a row. Did sign-in slow down or refuse for a while, "
        "while the correct password still worked from another network? (s = skip)",
        ""
    )
    rep.add(
        "test_account_note",
        "Reminder",
        "info",
        "The account you just created is a test account: block it later in the panel (customers cannot be deleted).",
        section=S
    )

# ================================================================ 3. connecting, limits, speed
def _prep(ctx, user, limit_s):
    """Prepare a test hotspot user with a random password and a time limit (an old one is removed first);
    returns the password."""
    ad = ctx.adapter
    pw = "%06d" % random.randint(0, 999999)
    ad.remove_user(user)
    ad.ensure_profile(TEST_PROFILE, DOWN_KBPS, UP_KBPS, 1)
    ad.upsert_user(
        user, TEST_PROFILE, limit_s, None, False, password=pw, comment="wifiyar selftest - safe to delete"
    )
    return pw

def _pick_host(ctx, exclude=()):
    """Waits for the phone to appear in the hotspot host list; returns {'mac','ip'} or None."""
    ctx.instruct(
        "Join the GUEST Wi-Fi with the device and open any http:// page (e.g. http://neverssl.com). Do NOT log in on the page."
    )
    hosts = None
    for attempt in range(3):
        ctx.pause("Press Enter when the device is connected")
        hosts, _ = ctx.wait(
            lambda: [
                h for h in ctx.hosts() if h["mac"] not in exclude and not h["authorized"] and not h["foreign"]
            ],
            60 if attempt == 0 else 25,
            3
        )
        if hosts:
            break
        old = [h for h in ctx.hosts() if h["mac"] not in exclude and not h["authorized"] and h["foreign"]]
        ctx.say(
            "  No device on the guest network yet." + (
                f" A device with an OLD address ({old[0]['ip']}) was seen: turn its Wi-Fi off and on, then open a web page." if old else " Check that it is on the GUEST Wi-Fi and open any http:// page."
            )
        )
        if ctx.ask("Try again?", "yn") == "n":
            break
    if not hosts:
        return None
    if len(hosts) == 1:
        h = hosts[0]
        ctx.say(f"  Found one device: {h['ip']} ({h['mac']})")
        return h if ctx.ask("Is that your device?", "yn") == "y" else None
    for i, h in enumerate(hosts, 1):
        ctx.say(f"  {i}) {h['ip']}  {h['mac']}")
    n = ctx.text("Number of your device: ")
    return hosts[int(n) - 1] if n.isdigit() and 1 <= int(n) <= len(hosts) else None

def _login(ctx, user, pw, host):
    """Log the test user in through the API and wait up to 15 s for an active session; returns (ok,
    message)."""
    try:
        ctx.adapter.login(user, pw, host["ip"], host["mac"])
    except RouterOSTrap as e:
        return False, e.message
    ok, _ = ctx.wait(lambda: ctx.adapter.list_active(ACTIVE_PREFIX), 15, 1)
    return bool(ok), "logged in" if ok else "login call returned but no active session appeared"

def _limit_test(ctx, S, sid, title, user, limit_s, extra=()):
    """Shared test for a hotspot limit: prepare a test user with `limit_s`, log it in on a free host and
    record the outcome as step `sid`."""
    rep, ad = ctx.rep, ctx.adapter
    pw = _prep(ctx, user, limit_s)
    host = _pick_host(ctx)
    if not host:
        return rep.add(
            sid,
            title,
            "skip",
            "no device was selected / found in the hotspot host list",
            "The device must be connected to the guest Wi-Fi and have opened a web page.",
            S
        )
    ok, msg = _login(ctx, user, pw, host)
    if not ok:
        return rep.add(sid, title, "fail", msg, "Section 1 first: hotspot, login mode 'api', RouterOS 7.", S)
    ctx.instruct(
        *extra,
        f"The router just logged the device in. Check that the internet works on it. It must be cut after about {limit_s} s. Waiting ..."
    )
    t0 = ctx.clock()
    ended, _ = ctx.wait(lambda: not ad.list_active(ACTIVE_PREFIX), limit_s + 240, 3)
    dur = ctx.clock() - t0
    u = ad.get_user(user)
    if not ended:
        rep.add(
            sid,
            title,
            "fail",
            f"session still active {dur:.0f} s after login (limit {limit_s} s)",
            "limit-uptime is not enforced: check the hotspot user profile.",
            S
        )
    else:
        rep.add(
            sid,
            title,
            "ok" if limit_s - 10 <= dur <= limit_s + 25 else "warn",
            f"session ended after {dur:.0f} s (limit {limit_s} s); router counted uptime {u['uptime_s'] if u else '?'} s",
            "Time off by more than 25 s.",
            S
        )
    ctx.manual(
        sid + "_phone",
        S,
        title + " - seen on the phone",
        "Did the internet stop on the device (and the login page come back)?",
        ""
    )

def sec3(ctx):
    """Section 3 (needs a person with a phone): real logins on a real device; skipped in non-interactive
    runs."""
    S, rep, ad = SECTION_NAMES["3"], ctx.rep, ctx.adapter
    if not ctx.interactive:
        return rep.add(
            "s3_skip", "Section 3 needs a person with a phone", "skip", "non-interactive run", section=S
        )
    if not ad.api_login_supported():
        return rep.add(
            "s3_nologin",
            "API login is not available on this RouterOS",
            "fail",
            "",
            "Upgrade RouterOS (section 1).",
            S
        )
    ctx.say(
        "\nSection 3 creates temporary test users on the router (zz_selftest_*). The sales database is not touched."
    )
    _limit_test(ctx, S, "t3_limit", "Time limit is enforced (120 s test user)", "zz_selftest_u1", 120)
    # u2: speed, one-device rule, suspend
    pw = _prep(ctx, "zz_selftest_u2", 900)
    a = _pick_host(ctx)
    if not a:
        return rep.add(
            "t3_u2", "Speed / device-limit / suspend tests", "skip", "no device selected", section=S
        )
    ok, msg = _login(ctx, "zz_selftest_u2", pw, a)
    if not ok:
        return rep.add("t3_u2", "Login of the second test user", "fail", msg, "", S)
    ctx.instruct(
        f"Run a speed test on the phone (fast.com or speedtest.net). Target: download about {DOWN_KBPS / 1000:.1f} Mbit/s, upload about {UP_KBPS / 1000:.1f} Mbit/s."
    )
    d, u = ctx.text("Download Mbit/s (Enter = skip): "), ""
    if d:
        u = ctx.text("Upload Mbit/s (Enter = skip): ")
    try:
        dv = float(d.replace(",", ".")) if d else None
        uv = float(u.replace(",", ".")) if u else None
    except ValueError:
        dv = uv = None
    td, tu = DOWN_KBPS / 1000, UP_KBPS / 1000
    if dv is None:
        rep.add("t3_speed", "Speed limit", "skip", "not measured", section=S)
    elif uv and 0.6 * tu <= dv <= 1.4 * tu and 0.6 * td <= uv <= 1.4 * td:
        rep.add(
            "t3_speed",
            "Speed limit",
            "fail",
            f"down {dv}, up {uv}: looks SWAPPED",
            "Download and upload limits are reversed in the profile (rx/tx).",
            S
        )
    else:
        rep.add(
            "t3_speed",
            "Speed limit",
            "ok" if 0.6 * td <= dv <= 1.4 * td and (uv is None or 0.6 * tu <= uv <= 1.4 * tu) else "warn",
            f"down {dv} (target {td}), up {uv} (target {tu}) Mbit/s",
            "Much faster than the limit: the hotspot queue is not applied (FastTrack, see section 1). "
            "Slower than the limit: the line itself is the bottleneck."
            if dv > 1.4 * td else "Far below the limit: the internet line itself is probably the bottleneck.",
            S
        )
    # one device per user
    if ctx.ask(
        "Do you have a SECOND device (laptop / another phone) to test the one-device rule?", "yn"
    ) == "y":
        b = _pick_host(ctx, exclude=(a["mac"],))
        if b:
            try:
                ad.login("zz_selftest_u2", pw, b["ip"], b["mac"])
                refused, why, other = False, "second login was ACCEPTED", False
            # real RouterOS says: "no more sessions are allowed for user ..."
            except RouterOSTrap as e:
                why = e.message
                refused = any(
                    w in why.lower() for w in (
                        "simultaneous", "already", "limit", "shared", "no more sessions"
                    )
                )
                other = not refused
            n = len(ad.list_active(ACTIVE_PREFIX))
            if other:
                rep.add(
                    "t3_device_limit",
                    "Second device with the same login is refused",
                    "warn",
                    f"refused for ANOTHER reason, so this proves nothing: {why}",
                    "Reconnect that device's Wi-Fi so it gets a guest address (10.x), open a web page and run section 3 again.",
                    S
                )
            else:
                rep.add(
                    "t3_device_limit",
                    "Second device with the same login is refused",
                    "ok" if refused and n == 1 else "fail",
                    f"{why}; active sessions: {n}",
                    "shared-users must be 1 in the profile.",
                    S
                )
            ad.kick(user="zz_selftest_u2")
            if other:
                rep.add(
                    "t3_device_swap",
                    "After the first device is disconnected, the second can log in",
                    "skip",
                    "second device could not log in at all (see above)",
                    section=S
                )
            else:
                try:
                    ad.login("zz_selftest_u2", pw, b["ip"], b["mac"])
                    ok2 = True
                except RouterOSTrap as e:
                    ok2 = False
                rep.add(
                    "t3_device_swap",
                    "After the first device is disconnected, the second can log in",
                    "ok" if ok2 else "fail",
                    "",
                    "",
                    S
                )
                a = b
        else:
            rep.add("t3_device_limit", "One-device rule", "skip", "second device not found", section=S)
    else:
        rep.add("t3_device_limit", "One-device rule", "skip", "skipped by you", section=S)
    # suspend (router side)
    if not ad.list_active(ACTIVE_PREFIX):
        ok, msg = _login(ctx, "zz_selftest_u2", pw, a)
        if not ok:
            return rep.add("t3_suspend", "Suspend test", "skip", "could not log in again: " + msg, section=S)
    ctx.instruct("Now the router will suspend the test user (like 'Suspend' in the panel).")
    t0 = ctx.clock()
    ad.upsert_user("zz_selftest_u2", TEST_PROFILE, 900, None, True)
    ad.kick(user="zz_selftest_u2")
    gone, _ = ctx.wait(lambda: not ad.list_active(ACTIVE_PREFIX), 15, 1)
    dt = ctx.clock() - t0
    rep.add(
        "t3_suspend",
        "Suspend cuts the session at once",
        "ok" if gone and dt <= 10 else "fail",
        f"session gone after {dt:.0f} s",
        "Router-side only. The panel's Suspend button goes through the worker: test it later.",
        S
    )
    ctx.manual(
        "t3_suspend_phone",
        S,
        "Suspend - seen on the phone",
        "Did the internet stop on the device right away?",
        ""
    )

# ================================================================ 4. stability / failures
def _wan_running(ctx):
    """True or False for the ether1 'running' flag, None when the interface is not found."""
    r, _ = ctx.rows("/interface/print", ["name=ether1"])
    return None if not r else r[0].get("running") == "true"

def _wan_cable_vps(ctx):
    """On the VPS the router cannot be read while its internet is cut, so the test is: unplug, plug back, and
    the tunnel (and the router API through it) must return by itself."""
    S, rep, ad = SECTION_NAMES["4"], ctx.rep, ctx.adapter
    def reachable():
        """True when the router answers through the tunnel on a fresh connection."""
        ad.close()
        try:
            ad.system_resource()
            return True
        except (RouterOSError, OSError):
            return False
    ctx.instruct(
        "Unplug the cable to the cafe's modem (ether1). The router will drop off the server for a while."
    )
    ctx.pause("Press Enter right AFTER you unplugged it")
    gone, el = ctx.wait(lambda: not reachable(), 60, 2)
    rep.add("t4_wan_down", "The server notices the router is gone", "ok" if gone else "warn",
            f"router unreachable after {el:.0f} s" if gone else "router still answers (another path to the internet?)",
            "", S)
    ctx.instruct("Plug the cable back in.")
    ctx.pause("Press Enter right AFTER you plugged it in")
    back, el2 = ctx.wait(reachable, 180, 4)
    rep.add("t4_wan_back", "The tunnel and the router API come back by themselves", "ok" if back else "fail",
            f"back after {el2:.0f} s" if back else "not back after 3 minutes",
            "WireGuard on the router: persistent keepalive and the modem DHCP lease.", S)


def sec4(ctx):
    """Section 4 (needs a person at the router): physical scenarios such as the internet cable and router
    reachability; skipped in non-interactive runs."""
    S, rep, ad, cfg = SECTION_NAMES["4"], ctx.rep, ctx.adapter, ctx.cfg
    if not ctx.interactive:
        return rep.add(
            "s4_skip", "Section 4 needs a person at the router", "skip", "non-interactive run", section=S
        )
    ctx.say(
        "\nSection 4 simulates failures. Keep the report window open; results are saved after every step."
    )
    # 4.1 internet cable
    if ctx.vps:
        _wan_cable_vps(ctx)
    elif _wan_running(ctx) is None:
        rep.add("t4_wan", "Internet cable test", "skip", "cannot read the state of ether1", section=S)
    else:
        ctx.instruct("Unplug the cable to the home modem (ether1).")
        ctx.pause("Press Enter right AFTER you unplugged it")
        down, el = ctx.wait(lambda: _wan_running(ctx) is False, 40, 2)
        rep.add(
            "t4_wan_down",
            "Router notices the unplugged internet cable",
            "ok" if down else "fail",
            f"ether1 link down after {el:.0f} s" if down else "ether1 still shows running",
            "Did you unplug the right cable?",
            S
        )
        if cfg.INTERNET_PROBES:
            ctx.sleep(6)
            st, d = health.check_internet(cfg)
            rep.add(
                "t4_internet_red",
                "Health check turns red without internet",
                "ok" if st == "down" else "warn",
                f"{st} {d}",
                "Another path to the internet exists, or the probes are wrong (INTERNET_PROBES).",
                S
            )
        ctx.instruct("Plug the cable back in.")
        ctx.pause("Press Enter right AFTER you plugged it in")
        up, el = ctx.wait(lambda: _wan_running(ctx), 60, 2)
        back, el2 = ctx.wait(
            lambda: health.check_internet(cfg)[0] == "ok", 120, 4
        ) if cfg.INTERNET_PROBES else (True, 0)
        rep.add(
            "t4_wan_back",
            "Internet comes back by itself",
            "ok" if up and back else "fail",
            f"link up after {el:.0f} s; internet after {el + el2:.0f} s",
            "Modem DHCP slow, or the router needs a DHCP-client renew.",
            S
        )
    # 4.2 router power cycle
    pw = _prep(ctx, "zz_selftest_u2", 900)
    before = ad.system_resource()
    ssids = _ssids(ctx)
    ctx.instruct(
        "Unplug the ROUTER's power for 30 seconds, then plug it in again. Wait for it to come back (about 1-2 minutes)."
    )
    ctx.pause("Press Enter right AFTER you unplugged the power")
    def probe():
        """True when the router answers an API call on a fresh connection."""
        ad.close()
        try:
            ad.system_resource()
            return True
        except (RouterOSError, OSError):
            return False
    went, el = ctx.wait(lambda: not probe(), 90, 2)
    if not went:
        rep.add(
            "t4_power",
            "Router power cycle",
            "fail",
            "the router never went offline",
            "Did you really cut its power?",
            S
        )
    else:
        back, el2 = ctx.wait(probe, 420, 5)
        if not back:
            rep.add(
                "t4_power",
                "Router power cycle",
                "fail",
                "router did not come back within 7 minutes",
                "Check the power adapter / the cable to the PC.",
                S
            )
        else:
            after = ad.system_resource()
            u = ad.get_user("zz_selftest_u2")
            hs = ad.hotspot_info(ctx.router["hotspot_server"])
            rep.add(
                "t4_power",
                "Router comes back after a power cycle",
                "ok",
                f"offline for about {el2:.0f} s",
                section=S
            )
            rep.add(
                "t4_power_cfg",
                "Config survived the restart (test user, hotspot server, Wi-Fi names)",
                "ok" if u and hs and (_ssids(ctx) == ssids) else "fail",
                f"user {'kept' if u else 'LOST'}; hotspot {'kept' if hs else 'LOST'}; Wi-Fi names {'same' if _ssids(ctx) == ssids else 'CHANGED'}",
                "Something was not saved to the router's flash.",
                S
            )
            rep.add(
                "t4_power_uptime",
                "Router really restarted",
                "ok" if after["uptime_s"] < before["uptime_s"] else "warn",
                f"uptime {before['uptime_s']} s -> {after['uptime_s']} s",
                section=S
            )
    # 4.3 enforcement without the app
    ctx.instruct(
        "STOP the web app and the worker now (close their windows). Limits must keep working with the app switched off."
    )
    ctx.pause("Press Enter when both are stopped")
    host, port = _portal(cfg)
    tries = 0
    while ctx.tcp_open(host, port) and tries < 5:
        tries += 1
        if ctx.ask(
            f"The web app STILL answers on {host}:{port}. Close its window (and the worker's), then answer y. (s = continue anyway)",
            "ys"
        ) == "s":
            break
    if ctx.tcp_open(host, port):
        rep.add(
            "t4_app_stopped",
            "Web app is stopped",
            "warn",
            "the portal port still answers - the test below does not prove independence from the app",
            "",
            S
        )
    else:
        rep.add("t4_app_stopped", "Web app is stopped", "ok", "", section=S)
    _limit_test(
        ctx,
        S,
        "t4_limit_no_app",
        "Time limit is enforced with the app OFF (90 s test user)",
        "zz_selftest_u3",
        90
    )
    rep.add(
        "t4_pc_cable",
        "PC-to-router cable pulled during a sale",
        "skip",
        "not automated: the sale is made in the panel, which needs this PC. Test it by hand later (see the checklist).",
        section=S
    )

def sec5(ctx):
    """Section 5: run automatic, read-only Alpha 7 website and operations diagnostics."""
    from . import selftest_alpha7
    selftest_alpha7.run(ctx)


SECTIONS = {"0": sec0, "1": sec1, "2": sec2, "3": sec3, "4": sec4, "5": sec5}

# ================================================================ cleanup + entry points
def cleanup(ctx):
    """Remove the test users, their sessions and the test profile from the router."""
    ad = ctx.adapter
    try:
        for u in TEST_USERS:
            ad.kick(user=u)
            ad.remove_user(u)
        ad.remove_profile(TEST_PROFILE)
        ctx.rep.add("cleanup", "Test users and profile removed from the router", "ok", section="Cleanup")
    except (RouterOSError, OSError) as e:
        ctx.rep.add(
            "cleanup",
            "Removing the test users failed",
            "warn",
            str(e)[:150],
            "In Winbox: IP > Hotspot > Users: delete zz_selftest_*; and the user profile zz_selftest.",
            "Cleanup"
        )

def run(
    cfg,
    conn,
    router_code=None,
    sections="0,1,2,3,4,5",
    vps=False,
    interactive=True,
    cleanup_only=False,
    outdir=None,
    **hooks
):
    """Returns (exit_code, report_base_path)."""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError, OSError):
        pass
    outdir = outdir or os.path.join(os.path.dirname(os.path.abspath(cfg.DB_PATH)), "selftest")
    rep = Report(outdir,
                 {"date": datetime.now().isoformat(timespec="seconds"), "wifiyar": __version__,
                  "python": platform.python_version(), "os": platform.platform(),
                  "sections": sections, "mode": "guided" if interactive else "automatic only"})
    selected = [x.strip() for x in sections.split(",") if x.strip() in SECTIONS]
    router_independent = bool(selected) and all(x == "5" for x in selected) and not cleanup_only
    if router_independent:
        router, adapter = None, None
    else:
        q = "SELECT * FROM routers" + (" WHERE code=?" if router_code else "")
        found = conn.execute(q, (router_code,) if router_code else ()).fetchall()
        if len(found) != 1:
            rep.add(
                "router",
                "Which router?",
                "fail",
                f"{len(found)} routers match",
                "Register one with Setup-Router.bat, or name it: selftest <router_code>.",
                "Start"
            )
            return 2, rep.base
        router = found[0]
        try:
            adapter = routers.build_adapter(cfg, router)
        # a wrong MASTER_KEY raises a crypto error whose type we do not want to guess
        except Exception as e:
            rep.add(
                "router_secret",
                "Cannot read the stored router password",
                "fail",
                f"{type(e).__name__}: {e}",
                "The .env (MASTER_KEY) differs from the one used when the router was registered. Run Setup-Router.bat again.",
                "Start"
            )
            return 2, rep.base
    ctx = Ctx(cfg, conn, router, adapter, rep, interactive=interactive, vps=vps, **hooks)
    try:
        if cleanup_only:
            cleanup(ctx)
        else:
            ctx.say(
                "\nWifiYar self-test. Answer y (as expected) / n (problem) / s (skip). Ctrl+C stops the test safely."
            )
            try:
                for k in selected:
                    ctx.say(f"\n=== {SECTION_NAMES[k]} ===")
                    SECTIONS[k](ctx)
            except KeyboardInterrupt:
                rep.add("abort", "Stopped by you (Ctrl+C)", "warn", "", section="Cleanup")
            except RouterOSError as e:
                rep.add(
                    "router_error",
                    "The router stopped answering during the test",
                    "fail",
                    str(e)[:200],
                    "Power? Cable? The API address allowed on the router must be this PC.",
                    "Cleanup"
                )
    finally:
        if not cleanup_only and adapter is not None:
            try:
                cleanup(ctx)
            except KeyboardInterrupt:
                pass
        if adapter is not None:
            adapter.close()
    c = rep.counts()
    print(
        f"\nDone: {c['ok']} OK, {c['warn']} warnings, {c['fail']} failed, {c['skip']} skipped.\nSend this file for review:\n  {rep.base}.md"
    )
    return (2 if c["fail"] else 0), rep.base

def main(cfg, conn, a):
    """Command-line entry: run the self-test for the chosen router and sections; interactive only on a
    terminal without --auto."""
    code, _ = run(
        cfg,
        conn,
        router_code=a.router_code,
        sections=a.sections,
        vps=bool(getattr(a, "vps", False)),
        interactive=not a.auto and sys.stdin.isatty(),
        cleanup_only=a.cleanup
    )
    return code
