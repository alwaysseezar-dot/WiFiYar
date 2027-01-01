"""Guards for the Windows/Linux setup scripts. They cannot be run here (no Windows, no router), so at least their STRUCTURE is checked:
no duplicated blocks, no swallowed errors, balanced brackets, passwords cleaned up, generated RouterOS script well formed."""
import glob, os, re, shutil, subprocess, unittest, collections
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PS = sorted(glob.glob(os.path.join(ROOT, "windows", "*.ps1")) + glob.glob(os.path.join(ROOT, "*.ps1")))
SH = sorted(glob.glob(os.path.join(ROOT, "deploy", "*.sh")))
BAT = sorted(glob.glob(os.path.join(ROOT, "*.bat")))

def read(p):
    return Path(p).read_text(encoding="utf-8")

def strip_ps(t):
    """Remove strings, here-strings and comments so brackets can be counted."""
    out, i, n = [], 0, len(t)
    while i < n:
        c = t[i]
        if t.startswith("@'", i) or t.startswith('@"', i):
            j = t.index(t[i + 1] + "@", i + 2)
            i = j + 2
            out.append("H")
            continue
        if c == "#":
            while i < n and t[i] != "\n":
                i += 1
            continue
        if c == "'":
            i += 1
            while i < n:
                if t[i] == "'":
                    if i + 1 < n and t[i + 1] == "'":
                        i += 2
                        continue
                    break
                i += 1
            i += 1
            out.append("S")
            continue
        if c == '"':
            i += 1
            while i < n:
                if t[i] == "`":
                    i += 2
                    continue
                if t[i] == '"':
                    break
                i += 1
            i += 1
            out.append("S")
            continue
        out.append(c)
        i += 1
    return "".join(out)

class TestScriptStructure(unittest.TestCase):
    def test_scripts_exist(self):
        for name in ("Setup-Network.ps1", "Setup-Router.ps1", "Setup-Telegram.ps1"):
            self.assertTrue(os.path.exists(os.path.join(ROOT, "windows", name)), name)
        self.assertGreaterEqual(len(SH), 2)

    def test_no_duplicated_blocks(self):                       # a botched patch once pasted half a script twice
        for f in PS + SH:
            lines = [
                l.strip() for l in read(f).splitlines() if len(l.strip()) >= 40
                and not l.strip().startswith("#")
            ]
            repeated = [l for l, c in collections.Counter(lines).items() if c > 1]
            if os.path.basename(f) == "install-server.sh":
                # The portal and optional cafe-site TLS virtual hosts intentionally share one certificate.
                shared_tls = {
                    "ssl_certificate /etc/letsencrypt/live/$PORTAL/fullchain.pem;",
                    "ssl_certificate_key /etc/letsencrypt/live/$PORTAL/privkey.pem;",
                    "include /etc/letsencrypt/options-ssl-nginx.conf;",
                    "ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;",
                }
                repeated = [line for line in repeated if line not in shared_tls]
            dups = [line[:70] for line in repeated]
            self.assertEqual(dups, [], f"{os.path.basename(f)} has repeated lines")

    def test_autostart_defaults_to_loopback_and_requires_explicit_lan_opt_in(self):
        script = read(os.path.join(ROOT, "windows", "Install-Autostart.ps1"))
        self.assertRegex(script, r"param\(\[switch\]\$Lan\)")
        first_code_line = next(
            line.strip() for line in script.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        )
        self.assertEqual(first_code_line, "param([switch]$Lan)")
        self.assertIn("$webExtra = if ($Lan) { '-Lan' } else { '' }", script)
        self.assertIn("'Start-Web.ps1'    $webExtra 'web.log'", script)
        self.assertNotRegex(script, r"Register-WyTask\s+'WifiYar Web'.*'-Lan'")
        web = read(os.path.join(ROOT, "windows", "Start-Web.ps1"))
        self.assertIn("if ($Lan) { '0.0.0.0' } else { '127.0.0.1' }", web)

    def test_powershell_is_ascii_and_balanced(self):
        for f in PS:
            raw = Path(f).read_bytes()
            raw.decode("ascii")                                    # Windows PowerShell 5.1 reads BOM-less files as ANSI
            body = strip_ps(raw.decode("ascii"))
            for a, b in ("{}", "()", "[]"):
                self.assertEqual(body.count(a), body.count(b), f"{os.path.basename(f)} unbalanced {a}{b}")

    def test_no_empty_catch_except_best_effort_detection(self):
        for f in PS:
            for n, line in enumerate(read(f).splitlines(), 1):
                if re.search(r"catch\s*\{\s*\}", line):
                    self.assertTrue("Get-NetRoute" in line or "Get-NetIPAddress" in line or self._detect_block(f, n),
                                    f"{os.path.basename(f)}:{n} swallows an error silently")

    @staticmethod
    def _detect_block(f, n):                                       # the multi-line LAN-IP detection try/catch
        lines = read(f).splitlines()
        return any("Get-NetIPAddress" in l for l in lines[max(0, n - 8):n])

    def test_every_try_has_catch_or_finally(self):
        for f in PS:
            t = strip_ps(read(f))
            self.assertLessEqual(
                len(re.findall(r"\btry\b", t)),
                len(re.findall(r"\b(catch|finally)\b", t)),
                os.path.basename(f)
            )

    def test_shell_scripts_parse(self):
        bash = shutil.which("bash")
        for f in SH:
            self.assertNotIn(b"\r", Path(f).read_bytes(), f"{os.path.basename(f)} has CRLF line endings")
            if bash:
                self.assertEqual(subprocess.run([bash, "-n", f]).returncode, 0, f)

    def test_bat_launchers_point_to_existing_scripts(self):
        for f in BAT:
            for m in re.findall(r'-File "%~dp0([^"]+)"', read(f)):
                self.assertTrue(
                    os.path.exists(os.path.join(ROOT, m.replace("\\", os.sep))),
                    f"{os.path.basename(f)} -> {m}"
                )

class TestPasswordHygiene(unittest.TestCase):
    def test_network_wizard_removes_its_temp_file_in_finally(self):
        t = read(os.path.join(ROOT, "windows", "Setup-Network.ps1"))
        self.assertEqual(len(re.findall(r"\$rsc = @'", t)), 1)
        self.assertRegex(t, r"finally\s*\{[^}]*Remove-Item \$tmp")
        self.assertRegex(t, r"catch\s*\{\s*Write-Host \('FAILED: '")           # errors are shown, not swallowed

    def test_router_wizard_removes_password_files(self):
        t = read(os.path.join(ROOT, "windows", "Setup-Router.ps1"))
        self.assertRegex(t, r"Remove-Item \(Join-Path \$out 'router_setup\.rsc'\)")
        self.assertRegex(t, r"Remove-Item \(Join-Path \$out 'api_password\.txt'\)")

    def test_ssh_commands_have_no_double_quotes(self):          # Windows PowerShell 5.1 does not escape them for native commands
        for name in ("Setup-Network.ps1", "Setup-Router.ps1"):
            for m in re.findall(
                r"^\s*\$cmd = '([^\n]*)'\s*$", read(os.path.join(ROOT, "windows", name)), re.M
            ):
                self.assertNotIn('"', m, name)

class TestSecretsAndRerun(unittest.TestCase):
    def setUp(self):
        self.net = read(os.path.join(ROOT, "windows", "Setup-Network.ps1"))
        self.rtr = read(os.path.join(ROOT, "windows", "Setup-Router.ps1"))

    def test_no_unencrypted_binary_backup(self):               # a .backup holds every password; /export (RouterOS 7) hides them
        self.assertNotIn("dont-encrypt", self.net)
        self.assertNotIn("backup save", self.net)
        self.assertIn("/export file=wifiyar-before-network", self.net)
        self.assertNotIn("show-sensitive", self.net)

    def test_router_script_can_be_applied_twice(self):          # a second run must not stop at "already have such ..."
        lines = [l.strip() for l in self.rtr.splitlines()]
        for n, l in enumerate(lines):
            if l.startswith("/user add") or l.startswith("/user group add"):
                self.fail(f"unconditional creation: {l[:60]}")
            if l.startswith("/certificate add"):
                self.assertIn("/certificate remove [find name=api-cert]", lines[n - 1])
                self.assertIn("api-ssl certificate=none", lines[n - 2])
        self.assertIn(":if ([:len [/user group find name=wifiyar-api]] = 0)", self.rtr)
        self.assertIn("/user set [find name=wifiyar]", self.rtr)                 # an existing user gets the NEW password
        self.assertNotIn("walled-garden ip add action=accept", self.rtr)        # entries are only added through WgLine (checked for existence)
        self.assertIn("function WgLine", self.rtr)

    def test_wizard_updates_an_already_registered_router(self):
        self.assertRegex(self.rtr, r"add-router .* --update")

    def test_router_wizard_uses_plain_api_without_ssh(self):            # by request: no SSH step, no certificate, plain API on 8728
        for name, txt in (("Setup-Router.ps1", self.rtr), ("Setup-Network.ps1", self.net)):
            code = "\n".join(l for l in txt.splitlines() if not l.strip().startswith("#"))
            self.assertNotRegex(code, r"(?i)\b(scp|ssh)\b", name)
            self.assertNotIn("StrictHostKeyChecking", code, name)
        self.assertRegex(self.rtr, r"add-router .*--port 8728 --no-tls")
        self.assertIn("/ip service set api disabled=no port=8728 address=$pcIp/32", self.rtr)
        self.assertNotIn("api-cert", self.rtr)
        self.assertNotIn("/certificate", self.rtr)
        self.assertNotIn("8729", self.rtr)
        self.assertIn("WIFIYAR-IMPORT-OK", self.rtr)
        self.assertRegex(self.rtr, r"Set-Clipboard -Value ' '")                  # the script holds the API password: clipboard is cleared

    def test_yes_no_prompts_insist_on_an_answer(self):                  # an empty answer used to skip the owner step instantly
        for name in (
            "setup_windows.ps1",
            os.path.join("windows", "Setup-Router.ps1"),
            os.path.join("windows", "Setup-Network.ps1")
        ):
            t = read(os.path.join(ROOT, name))
            self.assertIn("function Ask-YesNo", t, name)
            self.assertIn("FlushInputBuffer", t, name)
            self.assertRegex(t, r"Please type y or n", name)
        self.assertIn(
            "if (Ask-YesNo 'Create owner account now? (y/n)')", read(os.path.join(ROOT, "setup_windows.ps1"))
        )
        self.assertNotRegex(read(os.path.join(ROOT, "setup_windows.ps1")), r"\$answer\s*=\s*Read-Host")

class TestGeneratedRouterScript(unittest.TestCase):
    def render(self, **over):
        t = read(os.path.join(ROOT, "windows", "Setup-Network.ps1"))
        r = re.search(r"\$rsc = @'\n(.*?)\n'@", t, re.S).group(1)
        vals = dict(GUESTBAND="2ghz", STAFFBAND="5ghz", GUESTSSID="MyCafe", STAFFSSID="MyCafe-Staff",
            STAFFPASS="Sample#Pass1",
                    DOHOTSPOT="true", GNET="10.5.50", PWLINE='/user set [find name=admin] password="NewPass123"')
        vals.update(over)
        for k, v in vals.items():
            r = r.replace(f"@@{k}@@", v)
        return r

    def test_template_is_complete_and_balanced(self):
        r = self.render()
        self.assertEqual(re.findall(r"@@\w+@@", r), [])
        for a, b in ("{}", "[]", "()"):
            self.assertEqual(r.count(a), r.count(b), a + b)
        self.assertEqual(r.count('"') % 2, 0)
        self.assertEqual(r.rstrip().splitlines()[-1], ':put "WIFIYAR-NETWORK-OK"')    # success marker is the LAST line

    def test_safety_checks_come_before_any_change(self):
        r = self.render()
        first_change = min(
            r.index(x) for x in ("/export file=wifiyar-before-network", "/interface bridge add")
        )
        for check in (
            'WY-ABORT: this router has no /interface wifi menu',
            "bridge-guest already exists",
            "a hotspot already exists"
        ):
            self.assertLess(r.index(check), first_change, check)

    def test_admin_password_change_is_after_everything_else(self):
        r = self.render()
        self.assertGreater(r.index("/user set [find name=admin]"), r.index('WY-HOTSPOT-OK'))
        self.assertNotIn("/user set", self.render(PWLINE=""))

    def test_hotspot_can_be_switched_off(self):
        self.assertIn(":local doHotspot false", self.render(DOHOTSPOT="false"))

if __name__ == "__main__":
    unittest.main()
