#!/usr/bin/env bash
# WifiYar: private WireGuard tunnel between this VPS and the cafe MikroTik router (RouterOS 7.x).
# The ROUTER dials OUT to the VPS, so the cafe needs no public IP and no port forwarding.
#
#   Step 1 (VPS):    sudo bash deploy/setup-wireguard.sh
#                    -> creates the tunnel and writes the router commands to /root/wifiyar-router-files/
#   Step 2 (router): paste router_remote.rsc into Winbox > New Terminal (it prints the router's public key),
#                    and upload login.html + alogin.html to Files > hotspot
#   Step 3 (VPS):    sudo bash deploy/setup-wireguard.sh --add-router <ROUTER_PUBLIC_KEY>
#   Step 4 (VPS):    sudo bash deploy/setup-wireguard.sh --register
#                    -> reads the router certificate fingerprint, registers the router in WifiYar, runs the preflight
#
# Options: --endpoint IP_OR_DOMAIN   public address of this VPS as the router should reach it (default: detected)
#          --port 51820              WireGuard UDP port on the VPS
#          --router-code main        router code used in the login page and in WifiYar
set -Eeuo pipefail

WG_IF=${WG_IF:-wg0}
WG_DIR=${WG_DIR:-/etc/wireguard}
SERVER_TUN_IP=${SERVER_TUN_IP:-10.99.0.1}
ROUTER_TUN_IP=${ROUTER_TUN_IP:-10.99.0.2}
PORT=${WG_PORT:-51820}
ENDPOINT=${WG_ENDPOINT:-}
ROUTER_CODE=${ROUTER_CODE:-main}
APP_DIR=${APP_DIR:-/opt/wifiyar}
ENV_FILE=${ENV_FILE:-/etc/wifiyar/wifiyar.env}
SVC_USER=${SVC_USER:-wifiyar}
OUT_DIR=${OUT_DIR:-/root/wifiyar-router-files}
PW_FILE=${PW_FILE:-/root/wifiyar-router-api.txt}
SRC_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
MODE=setup
ROUTER_KEY=

say()  { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
note() { printf '   %s\n' "$*"; }
warn() { printf '\033[1;33m!! %s\033[0m\n' "$*" >&2; }
die()  { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

parse_args() {
  while [[ $# -gt 0 ]]; do
    case $1 in
      --add-router) MODE=add; ROUTER_KEY=${2:?--add-router needs the router public key}; shift 2 ;;
      --register) MODE=register; shift ;;
      --endpoint) ENDPOINT=${2:?}; shift 2 ;;
      --port) PORT=${2:?}; shift 2 ;;
      --router-code) ROUTER_CODE=${2:?}; shift 2 ;;
      -h|--help) sed -n '2,17p' "${BASH_SOURCE[0]}"; exit 0 ;;
      *) die "Unknown option: $1 (see --help)" ;;
    esac
  done
  [[ $ROUTER_CODE =~ ^[a-z0-9-]+$ ]] || die "--router-code may contain lowercase letters, digits and '-' only."
  [[ $PORT =~ ^[0-9]+$ ]] || die "--port must be a number."
}

wy() {
  runuser -u "$SVC_USER" -- env APP_DIR="$APP_DIR" ENV_FILE="$ENV_FILE" HOME="$APP_DIR" \
    bash -c 'cd "$APP_DIR" && set -a && . "$ENV_FILE" && set +a && exec venv/bin/python -m wifiyar.cli "$@"' _ "$@"
}

detect_endpoint() {
  [[ -n $ENDPOINT ]] && return 0
  ENDPOINT=$(curl -4 -fsS --max-time 6 https://api.ipify.org 2>/dev/null || true)
  if [[ -z $ENDPOINT ]]; then
    ENDPOINT=$(ip -4 route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src"){print $(i+1); exit}}' || true)
  fi
  [[ -n $ENDPOINT ]] || { ENDPOINT='<VPS-PUBLIC-IP>'; warn "Could not detect the public IP: edit the endpoint-address line of the router script or use --endpoint."; }
}

install_wireguard() {
  export DEBIAN_FRONTEND=noninteractive
  command -v wg >/dev/null 2>&1 || { apt-get update -y; apt-get install -y wireguard wireguard-tools; }
}

create_server_config() {
  mkdir -p "$WG_DIR"; chmod 700 "$WG_DIR"
  ( umask 077
    [[ -f $WG_DIR/${WG_IF}_server.key ]] || wg genkey > "$WG_DIR/${WG_IF}_server.key"
    wg pubkey < "$WG_DIR/${WG_IF}_server.key" > "$WG_DIR/${WG_IF}_server.pub"
    if [[ ! -f $WG_DIR/$WG_IF.conf ]]; then
      cat > "$WG_DIR/$WG_IF.conf" <<EOF
[Interface]
Address = $SERVER_TUN_IP/24
ListenPort = $PORT
PrivateKey = $(cat "$WG_DIR/${WG_IF}_server.key")
EOF
    fi
  )
}

start_tunnel() {
  systemctl enable "wg-quick@$WG_IF" >/dev/null 2>&1 || true
  if systemctl is-active --quiet "wg-quick@$WG_IF"; then systemctl restart "wg-quick@$WG_IF"; else systemctl start "wg-quick@$WG_IF"; fi
  if command -v ufw >/dev/null 2>&1 && [[ "$(ufw status 2>/dev/null)" == *"Status: active"* ]]; then ufw allow "$PORT/udp" >/dev/null; fi
}

ensure_api_password() {
  if [[ ! -f $PW_FILE ]]; then
    ( umask 077; openssl rand -base64 48 | tr -dc 'A-Za-z0-9' | cut -c1-24 > "$PW_FILE" )
  fi
  API_PW=$(head -n1 "$PW_FILE")
}

portal_domain() {
  local url=''
  [[ -f $ENV_FILE ]] && url=$(grep -E '^PUBLIC_BASE_URL=' "$ENV_FILE" | tail -n1 | cut -d= -f2- || true)
  url=${url#https://}; url=${url#http://}; url=${url%%/*}
  printf '%s' "${url:-portal.example.com}"
}

# Prints the RouterOS script. Variables used: SERVER_PUB ENDPOINT PORT API_PW PORTAL_HOST
render_router_rsc() {
  cat <<EOF
# WifiYar remote-router script (generated). RouterOS 7.x. Paste into Winbox > New Terminal.
# If a line says "already have such ..." it was done before: that is fine.

# --- 1) WireGuard tunnel to the VPS (the router dials out) ---
/interface wireguard add name=wg-wifiyar listen-port=13231 comment=wifiyar
/ip address add address=$ROUTER_TUN_IP/24 interface=wg-wifiyar comment=wifiyar
/interface wireguard peers add interface=wg-wifiyar public-key="$SERVER_PUB" endpoint-address=$ENDPOINT endpoint-port=$PORT allowed-address=$SERVER_TUN_IP/32 persistent-keepalive=25s comment=wifiyar
:do { /ip firewall filter add chain=input in-interface=wg-wifiyar action=accept place-before=0 comment="wifiyar tunnel" } on-error={ /ip firewall filter add chain=input in-interface=wg-wifiyar action=accept comment="wifiyar tunnel" }
:put "ROUTER PUBLIC KEY (give it to the VPS):"
:put [/interface wireguard get wg-wifiyar public-key]

# --- 2) API user + TLS API, reachable ONLY from the VPS tunnel address ---
/user group add name=wifiyar-api policy=read,write,api,test
/user add name=wifiyar group=wifiyar-api password="$API_PW" address=$SERVER_TUN_IP/32
/certificate add name=api-cert common-name=$ROUTER_TUN_IP days-valid=3650 key-usage=digital-signature,key-encipherment,tls-server
/certificate sign api-cert
:delay 10s
/ip service set api disabled=yes
/ip service set api-ssl certificate=api-cert disabled=no port=8729 address=$SERVER_TUN_IP/32

# --- 3) Walled garden: what customers may open before they log in ---
/ip hotspot walled-garden add dst-host=$PORTAL_HOST comment="wifiyar http"
/ip hotspot walled-garden ip add action=accept dst-host=$PORTAL_HOST comment="wifiyar https"
/ip hotspot walled-garden ip add action=accept dst-host=payment.zarinpal.com comment=zarinpal
/ip hotspot walled-garden ip add action=accept dst-host=www.zarinpal.com comment=zarinpal
/ip hotspot walled-garden ip add action=accept dst-host=*.shaparak.ir comment="bank pages"
EOF
}

# Hotspot login pages with the real portal domain and router code filled in.
render_hotspot_pages() {
  local f
  for f in login.html alogin.html; do
    sed -e "s#portal\.example\.com#$PORTAL_HOST#g" -e "s#ROUTER_CODE#$ROUTER_CODE#g" "$SRC_DIR/mikrotik/hotspot/$f" > "$OUT_DIR/$f"
  done
}

make_files() {
  SERVER_PUB=$(cat "$WG_DIR/${WG_IF}_server.pub")
  PORTAL_HOST=$(portal_domain)
  ensure_api_password
  ( umask 077; mkdir -p "$OUT_DIR"; render_router_rsc > "$OUT_DIR/router_remote.rsc" )
  render_hotspot_pages
  [[ $PORTAL_HOST != portal.example.com ]] || warn "PUBLIC_BASE_URL was not found in $ENV_FILE: run install-server.sh first, then run this script again."
}

do_setup() {
  say "Installing WireGuard"; install_wireguard
  say "Creating the tunnel on the VPS"; create_server_config; start_tunnel
  detect_endpoint
  say "Writing the router files"; make_files
  note "Server tunnel address: $SERVER_TUN_IP   router tunnel address: $ROUTER_TUN_IP   UDP port: $PORT   endpoint: $ENDPOINT"
  cat <<EOF

NEXT (on the router, with Winbox):
  A) Open $OUT_DIR/router_remote.rsc  (download it with scp / SFTP), copy ALL of it into Winbox > New Terminal.
     It prints "ROUTER PUBLIC KEY": copy that value.
  B) Upload  $OUT_DIR/login.html  and  alogin.html  into Winbox > Files > hotspot (replace the old ones).
     (Hotspot Setup must already exist on the router: IP > Hotspot > Hotspot Setup.)
  C) Back on the VPS:   sudo bash deploy/setup-wireguard.sh --add-router <THE ROUTER PUBLIC KEY>
  D) Then:              sudo bash deploy/setup-wireguard.sh --register
The API password is in $PW_FILE - delete that file and router_remote.rsc after step D (the password is stored encrypted in WifiYar).
EOF
}

do_add_router() {
  [[ $ROUTER_KEY =~ ^[A-Za-z0-9+/]{43}=$ ]] || die "That does not look like a WireGuard public key (44 characters ending with '=')."
  [[ -f $WG_DIR/$WG_IF.conf ]] || die "Run step 1 first:  sudo bash deploy/setup-wireguard.sh"
  if grep -qF "$ROUTER_KEY" "$WG_DIR/$WG_IF.conf"; then note "This router key is already configured."
  else
    ( umask 077; cat >> "$WG_DIR/$WG_IF.conf" <<EOF

[Peer]
# wifiyar router
PublicKey = $ROUTER_KEY
AllowedIPs = $ROUTER_TUN_IP/32
EOF
    )
    wg syncconf "$WG_IF" <(wg-quick strip "$WG_IF")
  fi
  say "Waiting for the router (up to 30 s)"
  local _
  for _ in $(seq 1 10); do
    if ping -c 1 -W 2 "$ROUTER_TUN_IP" >/dev/null 2>&1; then note "The router answers on $ROUTER_TUN_IP through the tunnel."; return 0; fi
    sleep 1
  done
  wg show "$WG_IF" || true
  warn "No answer yet. Check on the router: /interface wireguard peers print  (the VPS endpoint and public key must match) and that the VPS UDP port $PORT is open in every firewall."
}

do_register() {
  [[ -f $PW_FILE ]] || die "Run step 1 first (the API password file $PW_FILE is missing)."
  ensure_api_password
  say "Reading the router certificate"
  local fp
  fp=$(echo | timeout 15 openssl s_client -connect "$ROUTER_TUN_IP:8729" 2>/dev/null | openssl x509 -noout -fingerprint -sha256 2>/dev/null | cut -d= -f2 || true)
  [[ -n $fp ]] || die "Could not read the certificate on $ROUTER_TUN_IP:8729. Is router_remote.rsc fully applied and the tunnel up (ping $ROUTER_TUN_IP)?"
  note "Fingerprint: $fp"
  say "Registering the router in WifiYar"
  runuser -u "$SVC_USER" -- env APP_DIR="$APP_DIR" ENV_FILE="$ENV_FILE" HOME="$APP_DIR" WY_ROUTER_PW="$API_PW" \
    bash -c 'cd "$APP_DIR" && set -a && . "$ENV_FILE" && set +a && exec venv/bin/python -m wifiyar.cli add-router "$0" --name "$0" --host "$1" --username wifiyar --fingerprint "$2" --password-env WY_ROUTER_PW' \
    "$ROUTER_CODE" "$ROUTER_TUN_IP" "$fp"
  say "Preflight"
  wy preflight "$ROUTER_CODE" || warn "Preflight reported problems: read them above."
  note "Done. Delete $PW_FILE and $OUT_DIR/router_remote.rsc now."
}

main() {
  parse_args "$@"
  [[ $EUID -eq 0 ]] || die "Run as root:  sudo bash deploy/setup-wireguard.sh"
  trap 'printf "\n\033[1;31mFailed near line %s: %s\033[0m\nFix the cause and run the script again - it is safe to re-run.\n" "$LINENO" "$BASH_COMMAND" >&2' ERR
  case $MODE in
    setup) do_setup ;;
    add) do_add_router ;;
    register) do_register ;;
  esac
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then main "$@"; fi
