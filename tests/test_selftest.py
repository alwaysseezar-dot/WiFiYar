"""The guided self-test, run end to end against the fake router with a SIMULATED PERSON (answers, cable pulls, router power cycle).
What cannot be proven here: how a real RouterOS answers the extra read-only commands, and real phones. The logic and the report can."""
import json, os, re, tempfile, unittest
from pathlib import Path
from unittest import mock
from tests.support.env import Env
from wifiyar import preflight, selftest, selftest_alpha7

class Sim:
    """Virtual clock + scripted person. sleep() moves the fake router's time forward."""
    def __init__(self, env):
        self.e, self.t, self.n, self.app_up, self.wan_up, self.stopped_at = env, 0.0, 0, True, True, None
        env.router.extra.update({"/interface/print": lambda a,
            q: [{"name": "ether1", "running": "true" if self.wan_up else "false"}],
                            "/ip/address/print": [{"interface": "bridge-guest", "address": "10.5.0.1/24"}]})
    def clock(self):
        return self.t
    def sleep(self, s):
        self.e.router.advance(int(s))
        self.t += s
        if self.stopped_at is not None and self.t - self.stopped_at >= 40:
            self.stopped_at = None
            self.e.router.start()
            self.e.router.reboot()
    def ask(self, prompt, valid="yns"):
        return "y"
    def text(self, prompt):
        return ""
    def pause(self, msg):
        if "device is connected" in msg:
            self.n += 1
            self.e.router.add_host("AA:BB:CC:00:00:%02X" % self.n, "10.5.0.%d" % (10 + self.n))
        elif "unplugged the power" in msg:
            self.e.router.stop()
            self.stopped_at = self.t
        elif "unplugged it" in msg:
            self.wan_up = False
        elif "plugged it in" in msg:
            self.wan_up = True
        elif "both are stopped" in msg:
            self.app_up = False
    def tcp_open(self, host, port, timeout=3):
        return True if port == self.e.router.port else self.app_up
    def hooks(self):
        return dict(
            ask=self.ask,
            text=self.text,
            pause=self.pause,
            sleep=self.sleep,
            clock=self.clock,
            tcp_open=self.tcp_open,
            ping=lambda h: True,
            http_get=lambda url, timeout=6: (
                200, url, '{"ok":true,"data":{}}'
            ),
            local_ip=lambda h: "192.168.88.253",
            say=lambda m: None,
        )

class TestSelfTest(unittest.TestCase):
    def setUp(self):
        self.e = Env(PUBLIC_BASE_URL="http://192.168.88.253:5000")
        self.e.router.walled_ip = ["192.168.88.253"]
        self.out = os.path.join(self.e.dir, "st")
    def tearDown(self):
        self.e.close()

    def run_st(self, **kw):
        sim = Sim(self.e)
        code, base = selftest.run(self.e.cfg, self.e.conn, outdir=self.out, **{**sim.hooks(), **kw})
        return sim, code, base
    @staticmethod
    def status(base):
        report = json.loads(
            Path(base + ".json").read_text(encoding="utf-8")
        )
        return {s["id"]: s["status"] for s in report["steps"]}

    def test_full_guided_run_with_a_cooperative_person(self):
        sim, code, base = self.run_st()
        st = self.status(base)
        for sid in (
            "t3_limit",
            "t3_speed",
            "t3_device_limit",
            "t3_device_swap",
            "t3_suspend",
            "t4_wan_down",
            "t4_wan_back",
            "t4_power",
            "t4_power_cfg",
            "t4_power_uptime",
            "t4_limit_no_app",
            "cleanup"
        ):
            # the simulated person typed no numbers
            if sid == "t3_speed":
                continue
            self.assertEqual(st[sid], "ok", (sid, st.get(sid)))
        self.assertEqual(st["t3_speed"], "skip")
        # IP portal -> dst-address entry is recognised (was a false FAIL).
        self.assertEqual(st["pf_walled"], "ok")
        self.assertEqual(st["t4_app_stopped"], "ok")
        self.assertEqual(self.e.router.users, {}, "test users must be removed from the router")
        self.assertEqual(self.e.router.profiles.get("zz_selftest"), None)

    def test_report_has_no_secrets_and_is_saved(self):
        sim, code, base = self.run_st(sections="0,1")
        md = Path(base + ".md").read_text(encoding="utf-8")
        js = Path(base + ".json").read_text(encoding="utf-8")
        for blob in (md, js):
            self.assertNotIn("s3cret", blob)
            self.assertNotIn(self.e.cfg.SECRET_KEY, blob)
        self.assertIn("# WifiYar self-test report", md)
        self.assertIn("Summary", md)

    def test_non_interactive_run_never_asks(self):
        def boom(*a, **k):
            raise AssertionError("asked a question in --auto mode")
        sim, code, base = self.run_st(interactive=False, ask=boom, text=boom, pause=boom)
        st = self.status(base)
        self.assertEqual(st["s3_skip"], "skip")
        self.assertEqual(st["s4_skip"], "skip")
        self.assertEqual(st["m_wifi_names"], "skip")

    def test_wrong_limit_enforcement_is_reported_as_failure(self):
        # a router that ignores limit-uptime
        sim = Sim(self.e)
        real = self.e.router._enforce
        self.e.router._enforce = lambda u: None
        code, base = selftest.run(self.e.cfg, self.e.conn, outdir=self.out, sections="3", **sim.hooks())
        st = self.status(base)
        self.assertEqual(st["t3_limit"], "fail")
        self.assertEqual(code, 2)
        self.e.router._enforce = real

    def test_cleanup_removes_leftovers(self):
        ad = self.e.adapter()
        ad.ensure_profile("zz_selftest", 1000, 500, 1)
        ad.upsert_user("zz_selftest_u1", "zz_selftest", 60, None, False, password="1")
        sim, code, base = self.run_st(cleanup_only=True)
        self.assertEqual(self.e.router.users, {})
        self.assertEqual(self.status(base)["cleanup"], "ok")

    def test_unreadable_router_password_is_a_clear_failure(self):
        self.e.conn.execute("UPDATE routers SET secret_ref='enc:garbage'")
        sim, code, base = self.run_st()
        self.assertEqual(code, 2)
        self.assertEqual(self.status(base)["router_secret"], "fail")

    def test_redact_hides_passwords_and_long_tokens(self):
        t = selftest.redact("password=abc123 MASTER_KEY: zzz token=Q " + "A" * 40)
        self.assertNotIn("abc123", t)
        self.assertNotIn("zzz", t)
        self.assertNotIn("A" * 40, t)

    def test_preflight_walled_garden_for_ip_portal_uses_dst_address_in_the_hint(self):
        self.e.router.walled_ip = []
        c = {k["id"]: k for k in preflight.run(self.e.adapter(), self.e.routerrow(), self.e.cfg)}
        self.assertEqual(c["walled"]["status"], "fail")
        self.assertIn("dst-address=192.168.88.253", c["walled"]["hint"])

    def test_launchers_exist_and_cli_has_the_command(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.assertIn(
            "-File \"%~dp0windows\\Run-SelfTest.ps1\"",
            Path(root, "Run-SelfTest.bat").read_text(encoding="ascii")
        )
        self.assertIn('"selftest"', Path(root, "wifiyar", "cli.py").read_text(encoding="utf-8"))

    def fake_fasttrack(self, sim, **rule):
        rows = [{".id": "*F1", "action": "fasttrack-connection", "disabled": "false", **rule}]
        def setter(a, q):
            for r in rows:
                if r[".id"] == a[".id"]:
                    r.update({k: v for k, v in a.items() if k != ".id"})
            return []
        self.e.router.extra["/ip/firewall/filter/print"] = rows
        self.e.router.extra["/ip/firewall/filter/set"] = setter
        return rows

    def test_fasttrack_is_reported_and_not_changed_without_a_person(self):
        sim = Sim(self.e)
        rows = self.fake_fasttrack(sim)
        code, base = selftest.run(
            self.e.cfg,
            self.e.conn,
            outdir=self.out,
            sections="1",
            interactive=False,
            **{k: v for k, v in sim.hooks().items() if k not in ("ask", "text", "pause")}
        )
        steps = {s["id"]: s for s in json.loads(Path(base + ".json").read_text(encoding="utf-8"))["steps"]}
        self.assertEqual(steps["fasttrack"]["status"], "warn")
        self.assertIn("router-fasttrack", steps["fasttrack"]["hint"])
        self.assertNotIn("in-interface", rows[0])
        self.assertEqual(steps["ros"]["status"] in ("ok", "info"), True)             # an older RouterOS alone is no longer a warning

    def test_fasttrack_fix_is_offered_and_works_and_keeps_staff_traffic_fast(self):
        sim = Sim(self.e)
        rows = self.fake_fasttrack(sim)
        code, base = selftest.run(self.e.cfg, self.e.conn, outdir=self.out, sections="1",
            **sim.hooks())            # the simulated person answers y
        steps = {s["id"]: s for s in json.loads(Path(base + ".json").read_text(encoding="utf-8"))["steps"]}
        self.assertEqual(steps["fasttrack"]["status"], "ok")
        self.assertEqual(
            (rows[0]["in-interface"], rows[0]["out-interface"]), ("!bridge-guest", "!bridge-guest")
        )

    def test_fasttrack_rules_with_their_own_interface_conditions_are_left_alone(self):
        sim = Sim(self.e)
        rows = self.fake_fasttrack(sim, **{"in-interface-list": "LAN"})
        ad = self.e.adapter()
        self.assertEqual(ad.exclude_guest_from_fasttrack(), ([], ["*F1"]))
        self.assertNotIn("in-interface", rows[0])
        rows[0].pop("in-interface-list")
        self.assertEqual(ad.exclude_guest_from_fasttrack(), (["*F1"], []))
        self.assertEqual(ad.exclude_guest_from_fasttrack(), ([], []), "already safe: nothing to do")
        rows[0]["disabled"] = "true"
        rows[0].update({"in-interface": "x", "out-interface": "y"})
        self.assertEqual(ad.fasttrack_rules(), [], "a disabled rule is not a problem")

    def test_the_real_router_message_for_the_one_device_rule_counts_as_refused(self):
        from wifiyar.routeros.api import RouterOSTrap
        from unittest import mock
        sim = Sim(self.e)
        AdapterCls = type(self.e.adapter())
        real = AdapterCls.login
        calls = {"n": 0}
        def login(me, user, pw, ip, mac):
            calls["n"] += 1
            if calls["n"] == 3:
                raise RouterOSTrap("no more sessions are allowed for user " + user)
            return real(me, user, pw, ip, mac)
        with mock.patch.object(AdapterCls, "login", login):
            code, base = selftest.run(self.e.cfg, self.e.conn, outdir=self.out, sections="3", **sim.hooks())
        self.assertEqual(self.status(base)["t3_device_limit"], "ok")

    def test_one_device_check_is_inconclusive_when_login_fails_for_another_reason(self):
        from wifiyar.routeros.api import RouterOSTrap
        from unittest import mock
        sim = Sim(self.e)
        AdapterCls = type(self.e.adapter())
        real = AdapterCls.login
        calls = {"n": 0}
        def login(me, user, pw, ip, mac):
            calls["n"] += 1
            # what the real router said for the second device
            if calls["n"] >= 3 and user == "zz_selftest_u2":
                raise RouterOSTrap("unknown host IP " + ip)
            return real(me, user, pw, ip, mac)
        with mock.patch.object(AdapterCls, "login", login):
            code, base = selftest.run(self.e.cfg, self.e.conn, outdir=self.out, sections="3", **sim.hooks())
        st = self.status(base)
        self.assertEqual(
            st["t3_device_limit"], "warn", "a refusal for the wrong reason must not count as a pass"
        )
        self.assertEqual(st["t3_device_swap"], "skip")

    def test_picking_a_device_retries_and_ignores_devices_with_an_old_ip(self):
        # stale home-modem address: cannot log in
        sim = Sim(self.e)
        self.e.router.add_host("AA:AA:AA:00:00:01", "192.168.1.5")
        prompts = []
        orig = sim.ask
        sim.ask = lambda prompt, valid="yns": (prompts.append(prompt) or orig(prompt, valid))
        code, base = selftest.run(self.e.cfg, self.e.conn, outdir=self.out, sections="3", **sim.hooks())
        st = self.status(base)
        self.assertEqual(
            st["t3_limit"], "ok", "the real device must be found even though an old-IP host is listed first"
        )

    def test_stray_enter_cannot_skip_the_stop_the_app_step(self):
        # person pressed Enter WITHOUT closing the app
        sim = Sim(self.e)
        sim.pause = lambda msg: Sim.pause(sim, msg) if "both are stopped" not in msg else None
        answers = []
        orig = sim.ask
        def ask(prompt, valid="yns"):
            # now they really close it
            if "STILL answers" in prompt:
                answers.append(prompt)
                sim.app_up = False
                return "y"
            return orig(prompt, valid)
        sim.ask = ask
        code, base = selftest.run(self.e.cfg, self.e.conn, outdir=self.out, sections="4", **sim.hooks())
        st = self.status(base)
        self.assertEqual(len(answers), 1)
        self.assertEqual(st["t4_app_stopped"], "ok")

    def run_policy_section(self):
        sim = Sim(self.e)
        code, base = selftest.run(
            self.e.cfg, self.e.conn, outdir=self.out, sections="1", interactive=False,
            **{k: v for k, v in sim.hooks().items() if k not in ("ask", "text", "pause")}
        )
        return code, self.status(base)

    def test_hap_ax3_requires_the_wifi_menu_baseline_713(self):
        self.e.router.board_name = "hAP ax3"
        self.e.router.version = "7.12.1"
        code, st = self.run_policy_section()
        self.assertEqual(st["ros"], "fail")
        self.assertEqual(code, 2)

    def test_hap_ax3_at_or_above_713_passes_the_provisioning_baseline(self):
        self.e.router.board_name = "C53UiG+5HPaxD2HPaxD"
        self.e.router.version = "7.13"
        self.e.router.package_entries = [{"name": "wifi-qcom", "disabled": "false"}]
        self.e.router.extra["/interface/wifi/print"] = [
            {"name": "wifi1", "default-name": "wifi1", "configuration.ssid": "Cafe-Guest"},
            {"name": "wifi2", "default-name": "wifi2", "configuration.ssid": "Cafe-Staff"}
        ]
        code, st = self.run_policy_section()
        self.assertEqual(st["ros"], "ok")
        self.assertEqual(st["ax3_wifi"], "ok")

    def test_hap_ax3_missing_wifi_qcom_package_or_radio_fails(self):
        self.e.router.board_name = "hAP ax3"
        self.e.router.version = "7.14.1"
        self.e.router.extra["/interface/wifi/print"] = [
            {"name": "wifi1", "default-name": "wifi1", "configuration.ssid": "Cafe-Guest"},
            {"name": "wifi2", "default-name": "wifi2", "configuration.ssid": "Cafe-Staff"}
        ]
        code, st = self.run_policy_section()
        self.assertEqual(st["ax3_wifi"], "fail")
        self.e.router.package_entries = [{"name": "wifi-qcom", "disabled": "false"}]
        self.e.router.extra["/interface/wifi/print"] = [
            {"name": "wifi1", "default-name": "wifi1", "configuration.ssid": "Cafe-Guest"}
        ]
        code, st = self.run_policy_section()
        self.assertEqual(st["ax3_wifi"], "fail")
        self.e.router.package_entries = [{"name": "wifi-qcom", "disabled": "yes"}]
        self.e.router.extra["/interface/wifi/print"] = [
            {"name": "wifi1", "default-name": "wifi1"},
            {"name": "wifi2", "default-name": "wifi2"}
        ]
        code, st = self.run_policy_section()
        self.assertEqual(st["ax3_wifi"], "fail")

    def test_policy_audit_never_checks_downloads_installs_or_reboots(self):
        self.run_policy_section()
        forbidden = (
            "/system/package/update/check-for-updates",
            "/system/package/update/download",
            "/system/package/update/install",
            "/system/routerboard/upgrade",
            "/system/reboot",
        )
        self.assertFalse(
            [command for command in self.e.router.log if command in forbidden],
            "self-test must remain read-only for all update and reboot operations"
        )

    def test_stable_update_channel_https_and_certificate_validation_pass(self):
        code, st = self.run_policy_section()
        self.assertEqual(st["ros_update_channel"], "ok")
        self.assertEqual(st["ros_auto_updates"], "ok")
        self.assertEqual(st["routerboot"], "ok")

    def test_prerelease_routeros_version_is_rejected_on_hap_ax3(self):
        self.e.router.board_name = "hAP ax3"
        self.e.router.version = "7.26rc4"
        self.e.router.package_entries = [{"name": "wifi-qcom", "disabled": "false"}]
        self.e.router.extra["/interface/wifi/print"] = [
            {"name": "wifi1", "default-name": "wifi1"},
            {"name": "wifi2", "default-name": "wifi2"}
        ]
        code, st = self.run_policy_section()
        self.assertEqual(st["ros"], "fail")

    def test_non_stable_channel_http_or_disabled_certificate_check_warns(self):
        self.e.router.package_update = {
            "channel": "testing", "mode": "http", "check-certificate": "no"
        }
        code, st = self.run_policy_section()
        self.assertEqual(st["ros_update_channel"], "warn")

    def test_active_scheduler_cannot_install_routeros_automatically(self):
        self.e.router.scheduler_entries = [{
            "name": "nightly-upgrade", "disabled": "false",
            "on-event": "/system package update install"
        }]
        code, st = self.run_policy_section()
        self.assertEqual(st["ros_auto_updates"], "fail")
        self.assertEqual(code, 2)

    def test_scheduler_script_reference_is_resolved_without_leaking_script_source(self):
        self.e.router.scheduler_entries = [{
            "name": "nightly-upgrade", "disabled": "false",
            "on-event": "/system script run install_ros"
        }]
        self.e.router.script_entries = [{
            "name": "install_ros", "source": "/system/package/update/install"
        }]
        sim = Sim(self.e)
        code, base = selftest.run(
            self.e.cfg, self.e.conn, outdir=self.out, sections="1", interactive=False,
            **{k: v for k, v in sim.hooks().items() if k not in ("ask", "text", "pause")}
        )
        self.assertEqual(self.status(base)["ros_auto_updates"], "fail")
        with open(base + ".json", encoding="utf-8") as report_file:
            report = json.dumps(json.load(report_file))
        self.assertNotIn("/system/package/update/install", report)
        self.assertNotIn('"source"', report)
        self.assertEqual(code, 2)

    def test_nested_scripts_and_scheduled_update_download_are_detected(self):
        self.e.router.scheduler_entries = [{
            "name": "nightly-upgrade", "disabled": "false",
            "on-event": "/system script run launcher"
        }]
        self.e.router.script_entries = [
            {"name": "launcher", "source": "/system script run fetch_upgrade"},
            {"name": "fetch_upgrade", "source": "/system/package/update/download"}
        ]
        code, st = self.run_policy_section()
        self.assertEqual(st["ros_auto_updates"], "fail")

    def test_script_staging_auto_npk_with_fetch_is_detected(self):
        self.e.router.scheduler_entries = [{
            "name": "nightly-upgrade", "disabled": "false",
            "on-event": "/system script run stage_package"
        }]
        self.e.router.script_entries = [{
            "name": "stage_package",
            "source": '/tool/fetch url="https://example.invalid/routeros.npk" dst-path="routeros.auto.npk"'
        }]
        code, st = self.run_policy_section()
        self.assertEqual(st["ros_auto_updates"], "fail")

    def test_netwatch_and_traffic_monitor_install_commands_are_detected(self):
        self.e.router.netwatch_entries = [{
            "host": "198.51.100.1", "disabled": "false",
            "up-script": "/system/package/update/install"
        }]
        code, st = self.run_policy_section()
        self.assertEqual(st["ros_auto_updates"], "fail")
        self.e.router.netwatch_entries = []
        self.e.router.traffic_monitor_entries = [{
            "name": "upgrade-on-load", "disabled": "false",
            "on-event": "/system package update install"
        }]
        code, st = self.run_policy_section()
        self.assertEqual(st["ros_auto_updates"], "fail")

    def test_cmr_remote_control_warns_and_scheduled_cmr_upgrade_fails(self):
        self.e.router.cmr_client_entries = [{"enabled": "true"}]
        code, st = self.run_policy_section()
        self.assertEqual(st["ros_auto_updates"], "warn")
        self.e.router.cmr_client_entries = []
        self.e.router.cmr_upgrade_entries = [{
            "name": "scheduled", "enabled": "true", "schedule-time": "startup"
        }]
        code, st = self.run_policy_section()
        self.assertEqual(st["ros_auto_updates"], "fail")
        self.assertEqual(code, 2)

    def test_cmr_one_off_scheduled_upgrade_job_is_detected(self):
        self.e.router.cmr_job_entries = [{
            "name": "pending-upgrade", "state": "scheduled", "disabled": "false"
        }]
        code, st = self.run_policy_section()
        self.assertEqual(st["ros_auto_updates"], "fail")

    def test_disabled_scheduler_upgrade_action_is_not_reported_as_active(self):
        self.e.router.scheduler_entries = [{
            "name": "disabled-upgrade", "disabled": "true",
            "on-event": "/system package update install"
        }]
        code, st = self.run_policy_section()
        self.assertEqual(st["ros_auto_updates"], "ok")

    def test_cmr_queued_busy_job_is_detected(self):
        self.e.router.cmr_job_entries = [{
            "name": "pending-upgrade", "state": "queued (busy)", "disabled": "false"
        }]
        code, st = self.run_policy_section()
        self.assertEqual(st["ros_auto_updates"], "fail")

    def test_auto_package_and_routerboard_auto_upgrade_are_blocking(self):
        self.e.router.files = [{"name": "routeros-7.25.3-arm64.auto.npk"}]
        code, st = self.run_policy_section()
        self.assertEqual(st["ros_auto_updates"], "fail")
        self.e.router.files = []
        self.e.router.routerboard_settings = {"auto-upgrade": "yes"}
        code, st = self.run_policy_section()
        self.assertEqual(st["ros_auto_updates"], "fail")

    def test_routerboot_firmware_mismatch_is_a_warning_not_an_automatic_change(self):
        self.e.router.routerboard_firmware = {
            "current-firmware": "7.14.1", "upgrade-firmware": "7.25.3"
        }
        code, st = self.run_policy_section()
        self.assertEqual(st["routerboot"], "warn")
        self.assertEqual(st["ros_auto_updates"], "ok")

    def test_requirements_install_tzdata_on_windows_only(self):
        req = Path(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "requirements.txt"
        ).read_text(encoding="utf-8")
        self.assertIn('tzdata>=2024.1; sys_platform == "win32"', req)
        self.assertIn('gunicorn>=25.1; sys_platform != "win32"', req)

    def test_the_service_unit_option_needs_the_gunicorn_that_has_it(self):
        """R-305: `--no-control-socket` exists only from gunicorn 25.1; an older gunicorn refuses to start."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        unit = Path(root, "deploy", "wifiyar-web.service").read_text(encoding="utf-8")
        req = Path(root, "requirements.txt").read_text(encoding="utf-8")
        if "--no-control-socket" in unit:
            m = re.search(r"gunicorn>=(\d+)\.(\d+)", req)
            self.assertIsNotNone(m, "requirements.txt must name a minimum gunicorn")
            self.assertGreaterEqual((int(m.group(1)), int(m.group(2))), (25, 1))

if __name__ == "__main__":
    unittest.main()




class TestAlpha7AutomaticSelfTest(unittest.TestCase):
    """Exercise the unattended Alpha 7 checks with an isolated database and fake router."""

    def setUp(self):
        """Create a disposable database and output folder."""
        self.env = Env(PUBLIC_BASE_URL="http://127.0.0.1:5000")
        self.output = os.path.join(self.env.dir, "selftest")

    def tearDown(self):
        """Close the fake router and remove the temporary database."""
        self.env.close()

    def run_section(self, http_status=200, json_body='{"ok":true,"data":{}}', router_code="not-needed"):
        """Run the router-independent section 5 and return its report entries."""
        hooks = {
            "http_get": lambda url, timeout=8: (http_status, url, json_body),
            "say": lambda message: None,
        }
        code, base = selftest.run(
            self.env.cfg,
            self.env.conn,
            router_code=router_code,
            outdir=self.output,
            sections="5",
            interactive=False,
            **hooks,
        )
        with open(base + ".json", encoding="utf-8") as stream:
            report = json.load(stream)
        return code, {step["id"]: step for step in report["steps"]}


    def test_automatic_checks_cover_site_apis_and_operations_without_router_selection(self):
        """The normal report contains all automatic application diagnostics."""
        code, steps = self.run_section()
        self.assertEqual(code, 0)
        self.assertEqual(steps["a7_public_config"]["status"], "ok")
        self.assertEqual(steps["a7_public_day"]["status"], "ok")
        self.assertEqual(steps["a7_db_integrity"]["status"], "ok")
        self.assertEqual(steps["a7_audit_chain"]["status"], "ok")
        self.assertIn("a7_site_files", steps)
        self.assertNotEqual(steps["a7_site_api_base"]["status"], "fail")
        self.assertIn("a7_site_assets", steps)
        self.assertIn("a7_payment_config", steps)
        self.assertEqual(steps["a7_javascript"]["status"], "ok")
        self.assertNotIn("cleanup", steps)

    def test_public_reservation_api_failure_is_reported(self):
        """A non-200 or non-JSON public endpoint fails the self-test."""
        code, steps = self.run_section(http_status=503, json_body="upstream unavailable")
        self.assertEqual(steps["a7_public_config"]["status"], "fail")
        self.assertEqual(steps["a7_public_day"]["status"], "fail")
        self.assertEqual(code, 2)

    def test_missing_site_asset_is_reported_without_touching_live_site(self):
        """A disposable site tree proves that broken local links are detected."""
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "site"
            root.mkdir()
            (root / "index.html").write_text(
                '<img src="missing.webp"><script src="app.js"></script>',
                encoding="utf-8",
            )
            (root / "config.js").write_text(
                'window.CAFE_CONFIG = { API_BASE: "http://127.0.0.1:5000/api/v1" };',
                encoding="utf-8",
            )
            with mock.patch.object(selftest_alpha7, "SITE_DIR", root):
                code, steps = self.run_section()
        self.assertEqual(steps["a7_site_files"]["status"], "fail")
        self.assertEqual(steps["a7_site_assets"]["status"], "fail")

    def test_production_transport_and_payment_misconfiguration_are_detected(self):
        """Production checks flag insecure cookies and invalid online payment settings."""
        with mock.patch.object(self.env.cfg, "PRODUCTION", True):
            with mock.patch.object(self.env.cfg, "COOKIE_SECURE", False):
                with mock.patch.object(self.env.cfg, "PAYMENT_GATEWAY", "zarinpal"):
                    code, steps = self.run_section()
        self.assertEqual(steps["a7_prod_transport"]["status"], "fail")
        self.assertEqual(steps["a7_payment_config"]["status"], "fail")

    def test_selftest_does_not_create_sales_or_reservations(self):
        """The automatic diagnostics do not create business transactions."""
        tables = ("payments", "reservations", "food_orders", "tokens")
        before = {
            table: self.env.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in tables
        }
        self.run_section()
        after = {
            table: self.env.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in before
        }
        self.assertEqual(after, before)




class TestSelfTestOnAVps(unittest.TestCase):
    def setUp(self):
        self.e = Env(PUBLIC_BASE_URL="https://wifi.example.org")
        self.out = os.path.join(self.e.dir, "st")

    def tearDown(self):
        self.e.close()

    def run_vps(self, admin_code=403, tls=(True, "valid until x"), sections="0,2", interactive=False):
        sim = Sim(self.e)
        hooks = sim.hooks()
        hooks["http_get"] = lambda url, timeout=6: (admin_code if "/admin" in url else 200, url, "ok")
        hooks["tls_check"] = lambda host, port: tls
        hooks["local_ip"] = lambda h: "10.99.0.1"
        code, base = selftest.run(self.e.cfg, self.e.conn, outdir=self.out, vps=True, sections=sections,
                                  interactive=interactive, **hooks)
        with open(base + ".json", encoding="utf-8") as f:
            steps = json.load(f)["steps"]
        return {r["id"]: r["status"] for r in steps}

    def test_a_closed_panel_and_a_valid_certificate_are_fine_on_a_vps(self):
        st = self.run_vps()
        self.assertEqual(st["base_url"], "ok")
        self.assertEqual(st["tls"], "ok")
        self.assertEqual(st["http_admin"], "ok")
        self.assertEqual(st["offsite"], "warn")

    def test_an_open_panel_or_a_bad_certificate_is_reported(self):
        st = self.run_vps(admin_code=200, tls=(False, "SSLError"))
        self.assertEqual(st["http_admin"], "warn")
        self.assertEqual(st["tls"], "fail")

    def test_unplugging_the_modem_only_needs_the_tunnel_to_come_back(self):
        st = self.run_vps(sections="4", interactive=True)
        self.assertEqual(st["t4_wan_back"], "ok")
