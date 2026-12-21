# WifiYar - MikroTik (RouterOS 6.49+/7.x) setup template. READ AND ADAPT every <PLACEHOLDER>; run section by section.
# Test on the real router with docs/ACCEPTANCE_CHECKLIST_FA.md before opening the café.

# ---- 1) Least-privilege API user (no ssh/telnet/ftp/winbox/reboot/policy/password) ----------------------------
/user group add name=wifiyar-api policy=read,write,api,test
/user add name=wifiyar group=wifiyar-api password="<LONG-RANDOM-PASSWORD>" address=<BACKEND-IP>/32

# ---- 2) API over TLS only, reachable only from the backend (use a VPN/WireGuard if the backend is remote) ----
/certificate add name=api-cert common-name=<ROUTER-IP-OR-NAME> days-valid=3650 key-usage=digital-signature,key-encipherment,tls-server
/certificate sign api-cert
/ip service set api disabled=yes
/ip service set api-ssl certificate=api-cert disabled=no port=8729 address=<BACKEND-IP>/32
# Pin the certificate in WifiYar:  /certificate print detail  -> sha256 fingerprint -> add-router --fingerprint <hex>

# ---- 3) Hotspot on the customer LAN ---------------------------------------------------------------------------
# Assumes the GUEST bridge "bridge-guest" (the same name the Setup-Network wizard and the self-test use) = 10.5.0.1/24 with DHCP; adapt names.
/ip pool add name=hs-pool ranges=10.5.0.10-10.5.0.250
/ip hotspot profile add name=wifiyar hotspot-address=10.5.0.1 html-directory=wifiyar-hotspot login-by=http-pap,http-chap dns-name="" use-radius=no
/ip hotspot add name=hotspot1 interface=bridge-guest address-pool=hs-pool profile=wifiyar disabled=no
/ip hotspot user profile set default shared-users=1
# (WifiYar creates per-speed profiles named wy_<down>k_<up>k_d<devices> and users named wy<account-id> by itself.)

# ---- 4) Walled garden: what an UNAUTHENTICATED client may reach ------------------------------------------------
# portal (HTTP+HTTPS) and the payment gateway/bank pages. IP-level entries are needed for HTTPS.
/ip hotspot walled-garden ip add action=accept dst-host=portal.example.com comment="wifiyar portal"
/ip hotspot walled-garden ip add action=accept dst-host=payment.zarinpal.com comment="zarinpal"
/ip hotspot walled-garden ip add action=accept dst-host=www.zarinpal.com comment="zarinpal"
/ip hotspot walled-garden ip add action=accept dst-host=*.shaparak.ir comment="bank pages (list varies by bank - verify on a real payment)"
# Without these, online payment cannot complete inside the captive network (customers can also pay on mobile data).

# ---- 5) Upload mikrotik/hotspot/login.html + alogin.html into the router's "wifiyar-hotspot" folder, ----------
#         after replacing portal.example.com and ROUTER_CODE (the router code you registered in WifiYar).
/ip hotspot walled-garden add dst-host=portal.example.com comment="wifiyar portal (http)"

# ---- 6) REQUIRED: keep guests out of the router and out of the cafe's own network (POS, printer, cameras) ------------
# Every rule below is added with ":do { ... place-before=0 } on-error={ ... }": place-before=0 puts it ABOVE the accept rules, and the second form
# is used only when the chain is empty (place-before=0 fails there).
# (a) the router itself. Do NOT block ports 80/443/64872-64875 on input: the hotspot login page itself is served there.
:do { /ip firewall filter add chain=input in-interface=bridge-guest protocol=tcp dst-port=21,22,23,8291,8728,8729 action=drop comment="wifiyar: guests -> router mgmt" place-before=0 } on-error={ /ip firewall filter add chain=input in-interface=bridge-guest protocol=tcp dst-port=21,22,23,8291,8728,8729 action=drop comment="wifiyar: guests -> router mgmt" }
# (b) the internal network. "LAN" is the interface list of the default configuration (it holds the staff bridge); if yours has another name, adapt it.
:do { /ip firewall filter add chain=forward in-interface=bridge-guest out-interface-list=LAN action=drop comment="wifiyar: guests -> internal network" place-before=0 } on-error={ /ip firewall filter add chain=forward in-interface=bridge-guest out-interface-list=LAN action=drop comment="wifiyar: guests -> internal network" }
# (c) ONLY if the portal runs on a computer INSIDE the cafe network (not on a VPS): without this exception the guests could not open the portal.
#     Fill in the portal computer's address and port, then run it (it goes just above the rule from (b)).
# /ip firewall filter add chain=forward in-interface=bridge-guest dst-address=<PORTAL-LAN-IP> protocol=tcp dst-port=<PORTAL-PORT> action=accept comment="wifiyar: guests -> portal" place-before=[find comment="wifiyar: guests -> internal network"]
# (d) Layer-2 management (MAC-Winbox / MAC-Telnet / neighbour discovery) must not be answered on the guest Wi-Fi. "LAN" as above; skipped silently if the list does not exist.
:do { /tool mac-server set allowed-interface-list=LAN } on-error={ :put "mac-server: set allowed-interface-list to your staff interfaces by hand" }
:do { /tool mac-server mac-winbox set allowed-interface-list=LAN } on-error={ :put "mac-winbox: set allowed-interface-list to your staff interfaces by hand" }
:do { /ip neighbor discovery-settings set discover-interface-list=LAN } on-error={ :put "neighbor discovery: set discover-interface-list to your staff interfaces by hand" }
# TEST from a guest phone after connecting to the Wi-Fi: the router's own address on :8291, and the address of a device on the staff network, must NOT answer;
# the portal and the internet must still work. The self-test (section 1) reports "Guests cannot reach the cafe's own network".
