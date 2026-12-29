#!/usr/bin/env bash
# WifiYar server installer for a fresh Ubuntu VPS (24.04 recommended: it ships Python 3.12; WifiYar needs 3.11+).
#
# Run it as root from the unzipped project folder:
#     sudo bash deploy/install-server.sh
# or without questions:
#     sudo bash deploy/install-server.sh --portal portal.mycafe.ir --site cafe.mycafe.ir --email me@example.com --yes
#
# Safe to run again: existing keys/config are kept, the code is refreshed and the services are restarted.
# Before running: the DNS A records of the portal (and site) domain must already point to this server.
set -Eeuo pipefail

APP_DIR=${APP_DIR:-/opt/wifiyar}
DATA_DIR=${DATA_DIR:-/var/lib/wifiyar}
CONF_DIR=${CONF_DIR:-/etc/wifiyar}
ENV_FILE=${ENV_FILE:-$CONF_DIR/wifiyar.env}
SVC_USER=${SVC_USER:-wifiyar}
NGINX_AVAIL=${NGINX_AVAIL:-/etc/nginx/sites-available}
NGINX_ENABLED=${NGINX_ENABLED:-/etc/nginx/sites-enabled}
SRC_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)

PORTAL=${PORTAL_DOMAIN:-}
SITE=${SITE_DOMAIN:-}
EMAIL=${CERT_EMAIL:-}
ASSUME_YES=0
FIREWALL=1
CERT_OK=0
ACME_ROOT=${LE_WEBROOT:-/var/www/letsencrypt}
valid_ipv4() {   # four numbers 0-255 without leading zeros ("999.1.1.1" and "01.2.3.4" are refused); pure bash, no extra package needed
  local ip=$1 o; local -a p; IFS=. read -r -a p <<< "$ip"
  [[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ ]] || return 1
  for o in "${p[@]}"; do [[ $o =~ ^(0|[1-9][0-9]{0,2})$ ]] && (( o <= 255 )) || return 1; done
}
detect_tun_ip() {   # the address WireGuard really got (so /admin works from a tunnel that was set up with another address); empty if there is none
  local f="${WG_CONF:-/etc/wireguard/${WG_IF:-wg0}.conf}"
  [[ -r $f ]] || return 0
  sed -n 's/^[[:space:]]*Address[[:space:]]*=[[:space:]]*\([0-9]\{1,3\}\(\.[0-9]\{1,3\}\)\{3\}\)\/.*/\1/p' "$f" | head -n1
}
SERVER_TUN_IP=${SERVER_TUN_IP:-$(detect_tun_ip)}
SERVER_TUN_IP=${SERVER_TUN_IP:-10.99.0.1}      # same default as setup-wireguard.sh; set -u would otherwise stop write_nginx
ADMIN_ALLOW=${ADMIN_ALLOW:-}                     # optional, comma separated IPs/CIDRs that guests cannot use (owner's office / home), NEVER the cafe's own public IP
ADMIN_ACCESS_MODE=${ADMIN_ACCESS_MODE:-}           # restricted (default) or public-test (temporary test access; HTTPS + app login remain required)

say()  { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
note() { printf '   %s\n' "$*"; }
warn() { printf '\033[1;33m!! %s\033[0m\n' "$*" >&2; }
die()  { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

usage() {
  cat <<'EOF'
Usage: sudo bash deploy/install-server.sh [--portal DOMAIN] [--site DOMAIN] [--email ADDRESS] [--yes] [--no-firewall]
  --portal   domain of the panel + Wi-Fi login page + API, e.g. portal.mycafe.ir   (required)
  --site     domain of the customer reservation website, e.g. cafe.mycafe.ir        (optional)
  --email    e-mail for the Let's Encrypt certificate                                (required for HTTPS)
  --yes      do not ask questions (the first owner account is then created by you later)
  --no-firewall   do not touch ufw
Environment (optional):
  ADMIN_ALLOW=203.0.113.7,198.51.100.0/24   IPv4 addresses / CIDRs (comma separated) that may open /admin besides localhost and the tunnel network; never the cafe's own public IP (guests share it)
  SERVER_TUN_IP=10.99.0.1                   server address inside the WireGuard tunnel; its /24 network may open /admin too
  ADMIN_ACCESS_MODE=public-test              temporary test mode: remove source-IP gate from /admin and staff login API; HTTPS/password/2FA remain
EOF
}

chown_svc() { chown "$SVC_USER:$SVC_USER" "$@"; }

valid_domain() { [[ $1 =~ ^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$ ]]; }

ask_yes() {   # $1 = question; default answer is yes
  [[ $ASSUME_YES -eq 1 ]] && return 0
  local a; read -rp "$1 [Y/n] " a
  [[ -z $a || $a =~ ^[Yy] ]]
}

# Run the WifiYar command line as the service user, with the production environment loaded.
wy() {
  runuser -u "$SVC_USER" -- env APP_DIR="$APP_DIR" ENV_FILE="$ENV_FILE" HOME="$APP_DIR" \
    bash -c 'cd "$APP_DIR" && set -a && . "$ENV_FILE" && set +a && exec venv/bin/python -m wifiyar.cli "$@"' _ "$@"
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case $1 in
      --portal) PORTAL=${2:?--portal needs a value}; shift 2 ;;
      --site) SITE=${2:?--site needs a value}; shift 2 ;;
      --email) EMAIL=${2:?--email needs a value}; shift 2 ;;
      --yes|-y) ASSUME_YES=1; shift ;;
      --no-firewall) FIREWALL=0; shift ;;
      -h|--help) usage; exit 0 ;;
      *) die "Unknown option: $1 (see --help)" ;;
    esac
  done
}

collect_inputs() {
  if [[ -z $PORTAL && $ASSUME_YES -eq 0 ]]; then read -rp "Portal/panel domain (e.g. portal.mycafe.ir): " PORTAL; fi
  if [[ -z $SITE && $ASSUME_YES -eq 0 ]]; then read -rp "Reservation website domain (e.g. cafe.mycafe.ir, Enter to skip): " SITE; fi
  if [[ -z $EMAIL && $ASSUME_YES -eq 0 ]]; then read -rp "E-mail for the HTTPS certificate: " EMAIL; fi
  PORTAL=$(printf '%s' "$PORTAL" | tr '[:upper:]' '[:lower:]'); SITE=$(printf '%s' "$SITE" | tr '[:upper:]' '[:lower:]')
  [[ -n $PORTAL ]] || die "The portal domain is required (--portal)."
  valid_domain "$PORTAL" || die "'$PORTAL' does not look like a domain name."
  if [[ -n $SITE ]]; then
    valid_domain "$SITE" || die "'$SITE' does not look like a domain name."
    [[ $SITE != "$PORTAL" ]] || die "The site and the portal must use different (sub)domains."
  fi
  [[ $EMAIL == *@*.* ]] || die "A valid e-mail is required for the HTTPS certificate (--email)."
}

check_dns() {
  local my ip d
  my=$(curl -4 -fsS --max-time 6 https://api.ipify.org 2>/dev/null || true)
  for d in "$PORTAL" ${SITE:+"$SITE"}; do
    ip=$(getent ahostsv4 "$d" 2>/dev/null | awk 'NR==1{print $1}' || true)
    if [[ -z $ip ]]; then warn "$d does not resolve yet: the HTTPS step will fail until its DNS A record points to this server."
    elif [[ -n $my && $ip != "$my" ]]; then warn "$d points to $ip but this server's public IP looks like $my."
    else note "DNS ok: $d -> $ip"; fi
  done
}

install_packages() {
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -y
  apt-get install -y python3 python3-venv python3-pip nginx certbot python3-certbot-nginx rsync curl openssl ufw ca-certificates
  python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' ||
    die "Python 3.11 or newer is required (found $(python3 -V)). Use Ubuntu 24.04 for the VPS."
}

create_user() {
  id -u "$SVC_USER" >/dev/null 2>&1 || adduser --system --group --home "$APP_DIR" "$SVC_USER"
}

deploy_code() {
  mkdir -p "$APP_DIR" "$DATA_DIR" "$CONF_DIR"
  if [[ $(readlink -f "$SRC_DIR") != "$(readlink -f "$APP_DIR")" ]]; then
    rsync -a --delete --exclude '/venv/' --exclude '/data/' --exclude '/tests/' --exclude '__pycache__/' --exclude '/.env' "$SRC_DIR/" "$APP_DIR/"
  fi
  chown -R "$SVC_USER:$SVC_USER" "$APP_DIR"; chmod 755 "$APP_DIR"
  chown_svc "$DATA_DIR"; chmod 750 "$DATA_DIR"
  chown "root:$SVC_USER" "$CONF_DIR"; chmod 750 "$CONF_DIR"
}

setup_venv() {
  [[ -x $APP_DIR/venv/bin/python ]] || runuser -u "$SVC_USER" -- env HOME="$APP_DIR" python3 -m venv "$APP_DIR/venv"
  if ! runuser -u "$SVC_USER" -- env HOME="$APP_DIR" "$APP_DIR/venv/bin/pip" install -q --upgrade pip; then warn "pip upgrade failed (continuing)"; fi
  runuser -u "$SVC_USER" -- env HOME="$APP_DIR" "$APP_DIR/venv/bin/pip" install -q -r "$APP_DIR/requirements-lock.txt" ||
    die "pip could not install the requirements. If PyPI is unreachable from this server, set PIP_INDEX_URL to a mirror and run the script again."
}

fix_env_perms() {   # root owns the keys file; the service user may only READ it (a compromised service cannot rewrite its own settings)
  [[ -f $ENV_FILE ]] || return 0
  chown "root:$SVC_USER" "$ENV_FILE"; chmod 640 "$ENV_FILE"
}

write_env() {
  if [[ -f $ENV_FILE ]]; then note "Keeping the existing $ENV_FILE (keys are NOT regenerated)."; return; fi
  local sk mk
  sk=$("$APP_DIR/venv/bin/python" -c 'import secrets; print(secrets.token_urlsafe(48))')
  mk=$("$APP_DIR/venv/bin/python" -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')
  ( umask 077
    cat > "$ENV_FILE" <<EOF
# WifiYar production settings. One KEY=value per line, no trailing comments (systemd reads this file).
APP_ENV=production
SECRET_KEY=$sk
MASTER_KEY=$mk
DB_PATH=$DATA_DIR/wifiyar.db
BACKUP_DIR=$DATA_DIR/backups
PUBLIC_BASE_URL=https://$PORTAL
COOKIE_SECURE=1
TRUSTED_PROXY_HOPS=1
TIMEZONE=Asia/Tehran
CURRENCY=IRT
POLL_INTERVAL=15
INTERNET_PROBES=1.1.1.1:443,8.8.8.8:53
# Staff roles that MUST use two-step sign-in (TOTP). Each of them is sent to the 2FA setup page at the next sign-in. Empty = nobody is forced.
# Owner and manager are forced to use TOTP; developer is intentionally not forced by default.
REQUIRE_2FA_ROLES=owner,manager
# Nginx source-IP gate: restricted (default) or public-test (temporary; disable after testing).
ADMIN_ACCESS_MODE=restricted
# Online payment is OFF until you set both lines below (get the merchant code from Zarinpal):
# PAYMENT_GATEWAY=zarinpal
# ZARINPAL_MERCHANT_ID=
EOF
    if [[ -n $SITE ]]; then printf 'SITE_ORIGINS=https://%s\n' "$SITE" >> "$ENV_FILE"; fi
    cat >> "$ENV_FILE" <<'EOF'
# Staff bot (Telegram, or Bale with TELEGRAM_API_BASE=https://tapi.bale.ai). Keep the token secret.
# TELEGRAM_TOKEN=
# TELEGRAM_API_BASE=https://tapi.bale.ai
# TELEGRAM_CHAT_IDS=
# TELEGRAM_STAFF_MAP=
# Copy every backup OFF the server (a mounted folder or a command such as: rclone copy {file} remote:wifiyar)
# BACKUP_COPY_DIR=
# BACKUP_COPY_CMD=
EOF
  )
  fix_env_perms
  note "Created $ENV_FILE with fresh SECRET_KEY and MASTER_KEY."
}

load_admin_access_mode() {
  # A command-line environment override wins; otherwise keep the mode stored in the root-owned env file.
  if [[ -z $ADMIN_ACCESS_MODE && -f $ENV_FILE ]]; then
    ADMIN_ACCESS_MODE=$(awk -F= '$1 == "ADMIN_ACCESS_MODE" { value=$2 } END { print value }' "$ENV_FILE")
  fi
  ADMIN_ACCESS_MODE=${ADMIN_ACCESS_MODE:-restricted}
  [[ $ADMIN_ACCESS_MODE == restricted || $ADMIN_ACCESS_MODE == public-test ]] ||
    die "ADMIN_ACCESS_MODE must be 'restricted' or 'public-test' (got '$ADMIN_ACCESS_MODE')"
  local tmp
  tmp=$(mktemp "${ENV_FILE}.XXXXXX")
  awk -v mode="$ADMIN_ACCESS_MODE" 'BEGIN { done=0 }
    /^ADMIN_ACCESS_MODE=/ { if (!done) print "ADMIN_ACCESS_MODE=" mode; done=1; next }
    { print }
    END { if (!done) print "ADMIN_ACCESS_MODE=" mode }' "$ENV_FILE" > "$tmp"
  cat "$tmp" > "$ENV_FILE"
  rm -f "$tmp"
  fix_env_perms
}

patch_site() {
  local cfg="$APP_DIR/site/pi-cafe-reservation/config.js"
  [[ -n $SITE ]] || return 0
  [[ -f $cfg ]] || { warn "site config.js not found: edit API_BASE by hand."; return 0; }
  sed -i -E "s#API_BASE: *\"[^\"]*\"#API_BASE: \"https://$PORTAL/api/v1\"#" "$cfg"
  chown_svc "$cfg"
  note "Site config.js now points to https://$PORTAL/api/v1"
}

init_db() {
  wy init
  wy check
}

create_owner() {
  if [[ $ASSUME_YES -eq 1 ]]; then
    note "Create the first owner later with:  cd $APP_DIR && sudo bash deploy/install-server.sh   (or the create-owner command in the guide)"
    return 0
  fi
  local u
  read -rp "Username for the first owner account [admin]: " u; u=${u:-admin}
  wy create-owner "$u" || warn "The owner was not created (it may already exist). Retry later: see docs/SERVER_INSTALL_FA.md"
}

install_services() {
  cp "$SRC_DIR/deploy/wifiyar-web.service" "$SRC_DIR/deploy/wifiyar-worker.service" \
    "$SRC_DIR/deploy/wifiyar-watchdog.service" "$SRC_DIR/deploy/wifiyar-watchdog.timer" /etc/systemd/system/
  systemctl daemon-reload
  systemctl enable wifiyar-web wifiyar-worker
  systemctl enable --now wifiyar-watchdog.timer
  systemctl restart wifiyar-web wifiyar-worker
}

write_nginx() {
  local f="$NGINX_AVAIL/wifiyar"
  mkdir -p "$NGINX_AVAIL" "$NGINX_ENABLED" "$ACME_ROOT/.well-known/acme-challenge"
  valid_ipv4 "$SERVER_TUN_IP" || die "SERVER_TUN_IP='$SERVER_TUN_IP' is not an IPv4 address"
  [[ $ADMIN_ACCESS_MODE == restricted || $ADMIN_ACCESS_MODE == public-test ]] ||
    die "ADMIN_ACCESS_MODE must be 'restricted' or 'public-test' (got '$ADMIN_ACCESS_MODE')"
  local access_lines=""
  if [[ $ADMIN_ACCESS_MODE == restricted ]]; then
    access_lines="    allow 127.0.0.1;"
  local server_names=$PORTAL
  [[ -n $SITE ]] && server_names+=" $SITE"
  local acme_loc=$'  location ^~ /.well-known/acme-challenge/ {\n    root $ACME_ROOT;\n    default_type text/plain;\n    try_files $uri =404;\n  }\n'
  if [[ $CERT_OK -ne 1 ]]; then
    # Until a certificate is installed, port 80 serves ACME challenges only.
    cat > "$f" <<EOF
# Generated by install-server.sh. Application routes stay closed until HTTPS is ready.
server {
  listen 80;
  server_name $server_names;
$acme_loc
  location / { return 503; }
}
EOF
  else
    local proxy_conf=$'    proxy_pass http://127.0.0.1:8000;\n    proxy_set_header Host $host;\n    proxy_set_header X-Forwarded-For $remote_addr;\n    proxy_set_header X-Forwarded-Proto $scheme;\n'
    cat > "$f" <<EOF
# Generated by install-server.sh. All application traffic is served over HTTPS.
log_format wifiyar_noquery '\$remote_addr - [\$time_local] "\$request_method \$uri" \$status \$body_bytes_sent "\$http_user_agent"';
server {
  listen 80;
  server_name $server_names;
$acme_loc
  location / { return 301 https://\$host\$request_uri; }
}
server {
  listen 443 ssl;
  server_name $PORTAL;
  ssl_certificate /etc/letsencrypt/live/$PORTAL/fullchain.pem;
  ssl_certificate_key /etc/letsencrypt/live/$PORTAL/privkey.pem;
  include /etc/letsencrypt/options-ssl-nginx.conf;
  ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
  client_max_body_size 1m;
  access_log /var/log/nginx/wifiyar.access.log wifiyar_noquery;
  location /static/ { alias $APP_DIR/wifiyar/web/static/; expires 7d; }
  location /admin {
${access_lines}    deny all;
${proxy_conf}  }
  location /api/v1/auth/ {
${access_lines}    deny all;
${proxy_conf}  }
  location / {
${proxy_conf}  }
}
EOF
    if [[ -n $SITE ]]; then
      cat >> "$f" <<EOF

server {
  listen 443 ssl;
  server_name $SITE;
  ssl_certificate /etc/letsencrypt/live/$PORTAL/fullchain.pem;
  ssl_certificate_key /etc/letsencrypt/live/$PORTAL/privkey.pem;
  include /etc/letsencrypt/options-ssl-nginx.conf;
  ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
  root $APP_DIR/site/pi-cafe-reservation;
  index index.html;
  add_header X-Content-Type-Options nosniff always;
  add_header Referrer-Policy no-referrer always;
  location / { try_files \$uri \$uri/ =404; }
}
EOF
    fi
  fi
  ln -sf "$f" "$NGINX_ENABLED/wifiyar"
}

enable_nginx() {
  rm -f "$NGINX_ENABLED/default"
  nginx -t
  systemctl enable --now nginx
  systemctl reload nginx
}

get_cert() {
  local args=(-d "$PORTAL")
  [[ -n $SITE ]] && args+=(-d "$SITE")
  if certbot --nginx --non-interactive --agree-tos -m "$EMAIL" --redirect "${args[@]}"; then
    CERT_OK=1
    write_nginx
    nginx -t
    systemctl reload nginx
  else
    CERT_OK=0
    warn "The HTTPS certificate could not be issued (DNS not ready, or Let's Encrypt unreachable from this server)."
    warn "HTTP application access remains blocked; only ACME challenges are served. Fix DNS/network and re-run the installer."
    write_nginx
    nginx -t
    systemctl reload nginx
  fi
}

setup_firewall() {
  [[ $FIREWALL -eq 1 ]] || { note "Firewall step skipped (--no-firewall)."; return 0; }
  ask_yes "Enable the ufw firewall (SSH, 80, 443 and the WireGuard port 51820/udp)?" || { note "Firewall left unchanged."; return 0; }
  local sshp
  sshp=$(sshd -T 2>/dev/null | awk '/^port /{print $2; exit}' || true); sshp=${sshp:-22}
  ufw allow "$sshp/tcp"; ufw allow 80/tcp; ufw allow 443/tcp; ufw allow 51820/udp
  ufw --force enable
  note "ufw enabled (SSH port $sshp kept open). If your hosting panel has its own firewall, open the same ports there."
}

final_report() {
  sleep 4
  say "Result"
  if curl -fsS --max-time 8 http://127.0.0.1:8000/health >/dev/null 2>&1; then note "Web service answers on 127.0.0.1:8000"; else warn "The web service did not answer yet: journalctl -u wifiyar-web -n 50"; fi
  systemctl is-active --quiet wifiyar-worker && note "Worker is running" || warn "Worker is not running: journalctl -u wifiyar-worker -n 50"
  if [[ $CERT_OK -eq 1 ]]; then
    note "Panel:  https://$PORTAL/admin/login"
    if [[ $ADMIN_ACCESS_MODE == public-test ]]; then warn "Temporary public-test admin access is enabled. Restore with ADMIN_ACCESS_MODE=restricted when testing is finished."; fi
    [[ -n $SITE ]] && note "Site:   https://$SITE"
  else
    warn "Panel and site are intentionally unavailable until HTTPS is issued; HTTP application routes return 503."
  fi
  cat <<EOF

NEXT STEPS
  1) Back up the MASTER_KEY and SECRET_KEY lines of $ENV_FILE somewhere OFF this server. Without MASTER_KEY the router
     password cannot be recovered; without SECRET_KEY every unsold token and voucher login stops working after a restore.
  2) Connect the cafe router:   sudo bash deploy/setup-wireguard.sh
  3) Online payment / bot: edit $ENV_FILE (uncomment the lines, never share the values), then
         sudo systemctl restart wifiyar-web wifiyar-worker
  4) Keep a copy of the backups OFF this server: set BACKUP_COPY_DIR or BACKUP_COPY_CMD in $ENV_FILE (see
     docs/SERVER_INSTALL_FA.md). The panel warns about it every day until you do.
EOF
  if [[ $CERT_OK -ne 1 ]]; then
    warn "After DNS points to this server and port 80/443 are reachable, re-run the installer to retry HTTPS issuance."
  fi
}

main() {
  parse_args "$@"
  [[ $EUID -eq 0 ]] || die "Run as root:  sudo bash deploy/install-server.sh"
  command -v apt-get >/dev/null || die "This installer supports Ubuntu/Debian (apt) only."
  trap 'printf "\n\033[1;31mFailed near line %s: %s\033[0m\nFix the cause and run the script again - it is safe to re-run.\n" "$LINENO" "$BASH_COMMAND" >&2' ERR
  collect_inputs
  say "Checking DNS";               check_dns
  say "Installing system packages"; install_packages
  say "Creating the service user";  create_user
  say "Copying the application";    deploy_code
  say "Python environment";         setup_venv
  say "Settings and secret keys";   write_env; fix_env_perms; load_admin_access_mode
  say "Website config";             patch_site
  say "Database";                   init_db; create_owner
  say "Services";                   install_services
  say "Web server (nginx)";         write_nginx; enable_nginx
  say "HTTPS certificate";          get_cert
  say "Firewall";                   setup_firewall
  final_report
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then main "$@"; fi
\n'"    allow ${SERVER_TUN_IP%.*}.0/24;"
  local server_names=$PORTAL
  [[ -n $SITE ]] && server_names+=" $SITE"
  local acme_loc=$'  location ^~ /.well-known/acme-challenge/ {\n    root $ACME_ROOT;\n    default_type text/plain;\n    try_files $uri =404;\n  }\n'
  if [[ $CERT_OK -ne 1 ]]; then
    # Until a certificate is installed, port 80 serves ACME challenges only.
    cat > "$f" <<EOF
# Generated by install-server.sh. Application routes stay closed until HTTPS is ready.
server {
  listen 80;
  server_name $server_names;
$acme_loc
  location / { return 503; }
}
EOF
  else
    local proxy_conf=$'    proxy_pass http://127.0.0.1:8000;\n    proxy_set_header Host $host;\n    proxy_set_header X-Forwarded-For $remote_addr;\n    proxy_set_header X-Forwarded-Proto $scheme;\n'
    cat > "$f" <<EOF
# Generated by install-server.sh. All application traffic is served over HTTPS.
log_format wifiyar_noquery '\$remote_addr - [\$time_local] "\$request_method \$uri" \$status \$body_bytes_sent "\$http_user_agent"';
server {
  listen 80;
  server_name $server_names;
$acme_loc
  location / { return 301 https://\$host\$request_uri; }
}
server {
  listen 443 ssl;
  server_name $PORTAL;
  ssl_certificate /etc/letsencrypt/live/$PORTAL/fullchain.pem;
  ssl_certificate_key /etc/letsencrypt/live/$PORTAL/privkey.pem;
  include /etc/letsencrypt/options-ssl-nginx.conf;
  ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
  client_max_body_size 1m;
  access_log /var/log/nginx/wifiyar.access.log wifiyar_noquery;
  location /static/ { alias $APP_DIR/wifiyar/web/static/; expires 7d; }
  location /admin {
${access_lines}    deny all;
${proxy_conf}  }
  location /api/v1/auth/ {
${access_lines}    deny all;
${proxy_conf}  }
  location / {
${proxy_conf}  }
}
EOF
    if [[ -n $SITE ]]; then
      cat >> "$f" <<EOF

server {
  listen 443 ssl;
  server_name $SITE;
  ssl_certificate /etc/letsencrypt/live/$PORTAL/fullchain.pem;
  ssl_certificate_key /etc/letsencrypt/live/$PORTAL/privkey.pem;
  include /etc/letsencrypt/options-ssl-nginx.conf;
  ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
  root $APP_DIR/site/pi-cafe-reservation;
  index index.html;
  add_header X-Content-Type-Options nosniff always;
  add_header Referrer-Policy no-referrer always;
  location / { try_files \$uri \$uri/ =404; }
}
EOF
    fi
  fi
  ln -sf "$f" "$NGINX_ENABLED/wifiyar"
}

enable_nginx() {
  rm -f "$NGINX_ENABLED/default"
  nginx -t
  systemctl enable --now nginx
  systemctl reload nginx
}

get_cert() {
  local args=(-d "$PORTAL")
  [[ -n $SITE ]] && args+=(-d "$SITE")
  if certbot --nginx --non-interactive --agree-tos -m "$EMAIL" --redirect "${args[@]}"; then
    CERT_OK=1
    write_nginx
    nginx -t
    systemctl reload nginx
  else
    CERT_OK=0
    warn "The HTTPS certificate could not be issued (DNS not ready, or Let's Encrypt unreachable from this server)."
    warn "HTTP application access remains blocked; only ACME challenges are served. Fix DNS/network and re-run the installer."
    write_nginx
    nginx -t
    systemctl reload nginx
  fi
}

setup_firewall() {
  [[ $FIREWALL -eq 1 ]] || { note "Firewall step skipped (--no-firewall)."; return 0; }
  ask_yes "Enable the ufw firewall (SSH, 80, 443 and the WireGuard port 51820/udp)?" || { note "Firewall left unchanged."; return 0; }
  local sshp
  sshp=$(sshd -T 2>/dev/null | awk '/^port /{print $2; exit}' || true); sshp=${sshp:-22}
  ufw allow "$sshp/tcp"; ufw allow 80/tcp; ufw allow 443/tcp; ufw allow 51820/udp
  ufw --force enable
  note "ufw enabled (SSH port $sshp kept open). If your hosting panel has its own firewall, open the same ports there."
}

final_report() {
  sleep 4
  say "Result"
  if curl -fsS --max-time 8 http://127.0.0.1:8000/health >/dev/null 2>&1; then note "Web service answers on 127.0.0.1:8000"; else warn "The web service did not answer yet: journalctl -u wifiyar-web -n 50"; fi
  systemctl is-active --quiet wifiyar-worker && note "Worker is running" || warn "Worker is not running: journalctl -u wifiyar-worker -n 50"
  if [[ $CERT_OK -eq 1 ]]; then
    note "Panel:  https://$PORTAL/admin/login"
    [[ -n $SITE ]] && note "Site:   https://$SITE"
  else
    warn "Panel and site are intentionally unavailable until HTTPS is issued; HTTP application routes return 503."
  fi
  cat <<EOF

NEXT STEPS
  1) Back up the MASTER_KEY and SECRET_KEY lines of $ENV_FILE somewhere OFF this server. Without MASTER_KEY the router
     password cannot be recovered; without SECRET_KEY every unsold token and voucher login stops working after a restore.
  2) Connect the cafe router:   sudo bash deploy/setup-wireguard.sh
  3) Online payment / bot: edit $ENV_FILE (uncomment the lines, never share the values), then
         sudo systemctl restart wifiyar-web wifiyar-worker
  4) Keep a copy of the backups OFF this server: set BACKUP_COPY_DIR or BACKUP_COPY_CMD in $ENV_FILE (see
     docs/SERVER_INSTALL_FA.md). The panel warns about it every day until you do.
EOF
  if [[ $CERT_OK -ne 1 ]]; then
    warn "After DNS points to this server and port 80/443 are reachable, re-run the installer to retry HTTPS issuance."
  fi
}

main() {
  parse_args "$@"
  [[ $EUID -eq 0 ]] || die "Run as root:  sudo bash deploy/install-server.sh"
  command -v apt-get >/dev/null || die "This installer supports Ubuntu/Debian (apt) only."
  trap 'printf "\n\033[1;31mFailed near line %s: %s\033[0m\nFix the cause and run the script again - it is safe to re-run.\n" "$LINENO" "$BASH_COMMAND" >&2' ERR
  collect_inputs
  say "Checking DNS";               check_dns
  say "Installing system packages"; install_packages
  say "Creating the service user";  create_user
  say "Copying the application";    deploy_code
  say "Python environment";         setup_venv
  say "Settings and secret keys";   write_env; fix_env_perms
  say "Website config";             patch_site
  say "Database";                   init_db; create_owner
  say "Services";                   install_services
  say "Web server (nginx)";         write_nginx; enable_nginx
  say "HTTPS certificate";          get_cert
  say "Firewall";                   setup_firewall
  final_report
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then main "$@"; fi
\n'
    local a; for a in ${ADMIN_ALLOW//,/ }; do
      valid_ipv4 "${a%%/*}" && { [[ $a != */* ]] || [[ ${a#*/} =~ ^([0-9]|[12][0-9]|3[0-2])$ ]]; } || die "ADMIN_ALLOW entry '$a' is not an IPv4 address or IPv4/CIDR"
      access_lines+="    allow $a;"
  local server_names=$PORTAL
  [[ -n $SITE ]] && server_names+=" $SITE"
  local acme_loc=$'  location ^~ /.well-known/acme-challenge/ {\n    root $ACME_ROOT;\n    default_type text/plain;\n    try_files $uri =404;\n  }\n'
  if [[ $CERT_OK -ne 1 ]]; then
    # Until a certificate is installed, port 80 serves ACME challenges only.
    cat > "$f" <<EOF
# Generated by install-server.sh. Application routes stay closed until HTTPS is ready.
server {
  listen 80;
  server_name $server_names;
$acme_loc
  location / { return 503; }
}
EOF
  else
    local proxy_conf=$'    proxy_pass http://127.0.0.1:8000;\n    proxy_set_header Host $host;\n    proxy_set_header X-Forwarded-For $remote_addr;\n    proxy_set_header X-Forwarded-Proto $scheme;\n'
    cat > "$f" <<EOF
# Generated by install-server.sh. All application traffic is served over HTTPS.
log_format wifiyar_noquery '\$remote_addr - [\$time_local] "\$request_method \$uri" \$status \$body_bytes_sent "\$http_user_agent"';
server {
  listen 80;
  server_name $server_names;
$acme_loc
  location / { return 301 https://\$host\$request_uri; }
}
server {
  listen 443 ssl;
  server_name $PORTAL;
  ssl_certificate /etc/letsencrypt/live/$PORTAL/fullchain.pem;
  ssl_certificate_key /etc/letsencrypt/live/$PORTAL/privkey.pem;
  include /etc/letsencrypt/options-ssl-nginx.conf;
  ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
  client_max_body_size 1m;
  access_log /var/log/nginx/wifiyar.access.log wifiyar_noquery;
  location /static/ { alias $APP_DIR/wifiyar/web/static/; expires 7d; }
  location /admin {
${access_lines}    deny all;
${proxy_conf}  }
  location /api/v1/auth/ {
${access_lines}    deny all;
${proxy_conf}  }
  location / {
${proxy_conf}  }
}
EOF
    if [[ -n $SITE ]]; then
      cat >> "$f" <<EOF

server {
  listen 443 ssl;
  server_name $SITE;
  ssl_certificate /etc/letsencrypt/live/$PORTAL/fullchain.pem;
  ssl_certificate_key /etc/letsencrypt/live/$PORTAL/privkey.pem;
  include /etc/letsencrypt/options-ssl-nginx.conf;
  ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
  root $APP_DIR/site/pi-cafe-reservation;
  index index.html;
  add_header X-Content-Type-Options nosniff always;
  add_header Referrer-Policy no-referrer always;
  location / { try_files \$uri \$uri/ =404; }
}
EOF
    fi
  fi
  ln -sf "$f" "$NGINX_ENABLED/wifiyar"
}

enable_nginx() {
  rm -f "$NGINX_ENABLED/default"
  nginx -t
  systemctl enable --now nginx
  systemctl reload nginx
}

get_cert() {
  local args=(-d "$PORTAL")
  [[ -n $SITE ]] && args+=(-d "$SITE")
  if certbot --nginx --non-interactive --agree-tos -m "$EMAIL" --redirect "${args[@]}"; then
    CERT_OK=1
    write_nginx
    nginx -t
    systemctl reload nginx
  else
    CERT_OK=0
    warn "The HTTPS certificate could not be issued (DNS not ready, or Let's Encrypt unreachable from this server)."
    warn "HTTP application access remains blocked; only ACME challenges are served. Fix DNS/network and re-run the installer."
    write_nginx
    nginx -t
    systemctl reload nginx
  fi
}

setup_firewall() {
  [[ $FIREWALL -eq 1 ]] || { note "Firewall step skipped (--no-firewall)."; return 0; }
  ask_yes "Enable the ufw firewall (SSH, 80, 443 and the WireGuard port 51820/udp)?" || { note "Firewall left unchanged."; return 0; }
  local sshp
  sshp=$(sshd -T 2>/dev/null | awk '/^port /{print $2; exit}' || true); sshp=${sshp:-22}
  ufw allow "$sshp/tcp"; ufw allow 80/tcp; ufw allow 443/tcp; ufw allow 51820/udp
  ufw --force enable
  note "ufw enabled (SSH port $sshp kept open). If your hosting panel has its own firewall, open the same ports there."
}

final_report() {
  sleep 4
  say "Result"
  if curl -fsS --max-time 8 http://127.0.0.1:8000/health >/dev/null 2>&1; then note "Web service answers on 127.0.0.1:8000"; else warn "The web service did not answer yet: journalctl -u wifiyar-web -n 50"; fi
  systemctl is-active --quiet wifiyar-worker && note "Worker is running" || warn "Worker is not running: journalctl -u wifiyar-worker -n 50"
  if [[ $CERT_OK -eq 1 ]]; then
    note "Panel:  https://$PORTAL/admin/login"
    [[ -n $SITE ]] && note "Site:   https://$SITE"
  else
    warn "Panel and site are intentionally unavailable until HTTPS is issued; HTTP application routes return 503."
  fi
  cat <<EOF

NEXT STEPS
  1) Back up the MASTER_KEY and SECRET_KEY lines of $ENV_FILE somewhere OFF this server. Without MASTER_KEY the router
     password cannot be recovered; without SECRET_KEY every unsold token and voucher login stops working after a restore.
  2) Connect the cafe router:   sudo bash deploy/setup-wireguard.sh
  3) Online payment / bot: edit $ENV_FILE (uncomment the lines, never share the values), then
         sudo systemctl restart wifiyar-web wifiyar-worker
  4) Keep a copy of the backups OFF this server: set BACKUP_COPY_DIR or BACKUP_COPY_CMD in $ENV_FILE (see
     docs/SERVER_INSTALL_FA.md). The panel warns about it every day until you do.
EOF
  if [[ $CERT_OK -ne 1 ]]; then
    warn "After DNS points to this server and port 80/443 are reachable, re-run the installer to retry HTTPS issuance."
  fi
}

main() {
  parse_args "$@"
  [[ $EUID -eq 0 ]] || die "Run as root:  sudo bash deploy/install-server.sh"
  command -v apt-get >/dev/null || die "This installer supports Ubuntu/Debian (apt) only."
  trap 'printf "\n\033[1;31mFailed near line %s: %s\033[0m\nFix the cause and run the script again - it is safe to re-run.\n" "$LINENO" "$BASH_COMMAND" >&2' ERR
  collect_inputs
  say "Checking DNS";               check_dns
  say "Installing system packages"; install_packages
  say "Creating the service user";  create_user
  say "Copying the application";    deploy_code
  say "Python environment";         setup_venv
  say "Settings and secret keys";   write_env; fix_env_perms
  say "Website config";             patch_site
  say "Database";                   init_db; create_owner
  say "Services";                   install_services
  say "Web server (nginx)";         write_nginx; enable_nginx
  say "HTTPS certificate";          get_cert
  say "Firewall";                   setup_firewall
  final_report
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then main "$@"; fi
\n'
    done
    access_lines+="    deny all;"
  local server_names=$PORTAL
  [[ -n $SITE ]] && server_names+=" $SITE"
  local acme_loc=$'  location ^~ /.well-known/acme-challenge/ {\n    root $ACME_ROOT;\n    default_type text/plain;\n    try_files $uri =404;\n  }\n'
  if [[ $CERT_OK -ne 1 ]]; then
    # Until a certificate is installed, port 80 serves ACME challenges only.
    cat > "$f" <<EOF
# Generated by install-server.sh. Application routes stay closed until HTTPS is ready.
server {
  listen 80;
  server_name $server_names;
$acme_loc
  location / { return 503; }
}
EOF
  else
    local proxy_conf=$'    proxy_pass http://127.0.0.1:8000;\n    proxy_set_header Host $host;\n    proxy_set_header X-Forwarded-For $remote_addr;\n    proxy_set_header X-Forwarded-Proto $scheme;\n'
    cat > "$f" <<EOF
# Generated by install-server.sh. All application traffic is served over HTTPS.
log_format wifiyar_noquery '\$remote_addr - [\$time_local] "\$request_method \$uri" \$status \$body_bytes_sent "\$http_user_agent"';
server {
  listen 80;
  server_name $server_names;
$acme_loc
  location / { return 301 https://\$host\$request_uri; }
}
server {
  listen 443 ssl;
  server_name $PORTAL;
  ssl_certificate /etc/letsencrypt/live/$PORTAL/fullchain.pem;
  ssl_certificate_key /etc/letsencrypt/live/$PORTAL/privkey.pem;
  include /etc/letsencrypt/options-ssl-nginx.conf;
  ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
  client_max_body_size 1m;
  access_log /var/log/nginx/wifiyar.access.log wifiyar_noquery;
  location /static/ { alias $APP_DIR/wifiyar/web/static/; expires 7d; }
  location /admin {
${access_lines}    deny all;
${proxy_conf}  }
  location /api/v1/auth/ {
${access_lines}    deny all;
${proxy_conf}  }
  location / {
${proxy_conf}  }
}
EOF
    if [[ -n $SITE ]]; then
      cat >> "$f" <<EOF

server {
  listen 443 ssl;
  server_name $SITE;
  ssl_certificate /etc/letsencrypt/live/$PORTAL/fullchain.pem;
  ssl_certificate_key /etc/letsencrypt/live/$PORTAL/privkey.pem;
  include /etc/letsencrypt/options-ssl-nginx.conf;
  ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
  root $APP_DIR/site/pi-cafe-reservation;
  index index.html;
  add_header X-Content-Type-Options nosniff always;
  add_header Referrer-Policy no-referrer always;
  location / { try_files \$uri \$uri/ =404; }
}
EOF
    fi
  fi
  ln -sf "$f" "$NGINX_ENABLED/wifiyar"
}

enable_nginx() {
  rm -f "$NGINX_ENABLED/default"
  nginx -t
  systemctl enable --now nginx
  systemctl reload nginx
}

get_cert() {
  local args=(-d "$PORTAL")
  [[ -n $SITE ]] && args+=(-d "$SITE")
  if certbot --nginx --non-interactive --agree-tos -m "$EMAIL" --redirect "${args[@]}"; then
    CERT_OK=1
    write_nginx
    nginx -t
    systemctl reload nginx
  else
    CERT_OK=0
    warn "The HTTPS certificate could not be issued (DNS not ready, or Let's Encrypt unreachable from this server)."
    warn "HTTP application access remains blocked; only ACME challenges are served. Fix DNS/network and re-run the installer."
    write_nginx
    nginx -t
    systemctl reload nginx
  fi
}

setup_firewall() {
  [[ $FIREWALL -eq 1 ]] || { note "Firewall step skipped (--no-firewall)."; return 0; }
  ask_yes "Enable the ufw firewall (SSH, 80, 443 and the WireGuard port 51820/udp)?" || { note "Firewall left unchanged."; return 0; }
  local sshp
  sshp=$(sshd -T 2>/dev/null | awk '/^port /{print $2; exit}' || true); sshp=${sshp:-22}
  ufw allow "$sshp/tcp"; ufw allow 80/tcp; ufw allow 443/tcp; ufw allow 51820/udp
  ufw --force enable
  note "ufw enabled (SSH port $sshp kept open). If your hosting panel has its own firewall, open the same ports there."
}

final_report() {
  sleep 4
  say "Result"
  if curl -fsS --max-time 8 http://127.0.0.1:8000/health >/dev/null 2>&1; then note "Web service answers on 127.0.0.1:8000"; else warn "The web service did not answer yet: journalctl -u wifiyar-web -n 50"; fi
  systemctl is-active --quiet wifiyar-worker && note "Worker is running" || warn "Worker is not running: journalctl -u wifiyar-worker -n 50"
  if [[ $CERT_OK -eq 1 ]]; then
    note "Panel:  https://$PORTAL/admin/login"
    [[ -n $SITE ]] && note "Site:   https://$SITE"
  else
    warn "Panel and site are intentionally unavailable until HTTPS is issued; HTTP application routes return 503."
  fi
  cat <<EOF

NEXT STEPS
  1) Back up the MASTER_KEY and SECRET_KEY lines of $ENV_FILE somewhere OFF this server. Without MASTER_KEY the router
     password cannot be recovered; without SECRET_KEY every unsold token and voucher login stops working after a restore.
  2) Connect the cafe router:   sudo bash deploy/setup-wireguard.sh
  3) Online payment / bot: edit $ENV_FILE (uncomment the lines, never share the values), then
         sudo systemctl restart wifiyar-web wifiyar-worker
  4) Keep a copy of the backups OFF this server: set BACKUP_COPY_DIR or BACKUP_COPY_CMD in $ENV_FILE (see
     docs/SERVER_INSTALL_FA.md). The panel warns about it every day until you do.
EOF
  if [[ $CERT_OK -ne 1 ]]; then
    warn "After DNS points to this server and port 80/443 are reachable, re-run the installer to retry HTTPS issuance."
  fi
}

main() {
  parse_args "$@"
  [[ $EUID -eq 0 ]] || die "Run as root:  sudo bash deploy/install-server.sh"
  command -v apt-get >/dev/null || die "This installer supports Ubuntu/Debian (apt) only."
  trap 'printf "\n\033[1;31mFailed near line %s: %s\033[0m\nFix the cause and run the script again - it is safe to re-run.\n" "$LINENO" "$BASH_COMMAND" >&2' ERR
  collect_inputs
  say "Checking DNS";               check_dns
  say "Installing system packages"; install_packages
  say "Creating the service user";  create_user
  say "Copying the application";    deploy_code
  say "Python environment";         setup_venv
  say "Settings and secret keys";   write_env; fix_env_perms
  say "Website config";             patch_site
  say "Database";                   init_db; create_owner
  say "Services";                   install_services
  say "Web server (nginx)";         write_nginx; enable_nginx
  say "HTTPS certificate";          get_cert
  say "Firewall";                   setup_firewall
  final_report
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then main "$@"; fi
\n'
  else
    warn "PUBLIC TEST ACCESS ENABLED: /admin and /api/v1/auth are reachable from any source IP; application login and HTTPS remain required."
    access_lines+="    # TEST ONLY: source-IP restriction intentionally disabled; application authentication remains active."
  local server_names=$PORTAL
  [[ -n $SITE ]] && server_names+=" $SITE"
  local acme_loc=$'  location ^~ /.well-known/acme-challenge/ {\n    root $ACME_ROOT;\n    default_type text/plain;\n    try_files $uri =404;\n  }\n'
  if [[ $CERT_OK -ne 1 ]]; then
    # Until a certificate is installed, port 80 serves ACME challenges only.
    cat > "$f" <<EOF
# Generated by install-server.sh. Application routes stay closed until HTTPS is ready.
server {
  listen 80;
  server_name $server_names;
$acme_loc
  location / { return 503; }
}
EOF
  else
    local proxy_conf=$'    proxy_pass http://127.0.0.1:8000;\n    proxy_set_header Host $host;\n    proxy_set_header X-Forwarded-For $remote_addr;\n    proxy_set_header X-Forwarded-Proto $scheme;\n'
    cat > "$f" <<EOF
# Generated by install-server.sh. All application traffic is served over HTTPS.
log_format wifiyar_noquery '\$remote_addr - [\$time_local] "\$request_method \$uri" \$status \$body_bytes_sent "\$http_user_agent"';
server {
  listen 80;
  server_name $server_names;
$acme_loc
  location / { return 301 https://\$host\$request_uri; }
}
server {
  listen 443 ssl;
  server_name $PORTAL;
  ssl_certificate /etc/letsencrypt/live/$PORTAL/fullchain.pem;
  ssl_certificate_key /etc/letsencrypt/live/$PORTAL/privkey.pem;
  include /etc/letsencrypt/options-ssl-nginx.conf;
  ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
  client_max_body_size 1m;
  access_log /var/log/nginx/wifiyar.access.log wifiyar_noquery;
  location /static/ { alias $APP_DIR/wifiyar/web/static/; expires 7d; }
  location /admin {
${access_lines}    deny all;
${proxy_conf}  }
  location /api/v1/auth/ {
${access_lines}    deny all;
${proxy_conf}  }
  location / {
${proxy_conf}  }
}
EOF
    if [[ -n $SITE ]]; then
      cat >> "$f" <<EOF

server {
  listen 443 ssl;
  server_name $SITE;
  ssl_certificate /etc/letsencrypt/live/$PORTAL/fullchain.pem;
  ssl_certificate_key /etc/letsencrypt/live/$PORTAL/privkey.pem;
  include /etc/letsencrypt/options-ssl-nginx.conf;
  ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
  root $APP_DIR/site/pi-cafe-reservation;
  index index.html;
  add_header X-Content-Type-Options nosniff always;
  add_header Referrer-Policy no-referrer always;
  location / { try_files \$uri \$uri/ =404; }
}
EOF
    fi
  fi
  ln -sf "$f" "$NGINX_ENABLED/wifiyar"
}

enable_nginx() {
  rm -f "$NGINX_ENABLED/default"
  nginx -t
  systemctl enable --now nginx
  systemctl reload nginx
}

get_cert() {
  local args=(-d "$PORTAL")
  [[ -n $SITE ]] && args+=(-d "$SITE")
  if certbot --nginx --non-interactive --agree-tos -m "$EMAIL" --redirect "${args[@]}"; then
    CERT_OK=1
    write_nginx
    nginx -t
    systemctl reload nginx
  else
    CERT_OK=0
    warn "The HTTPS certificate could not be issued (DNS not ready, or Let's Encrypt unreachable from this server)."
    warn "HTTP application access remains blocked; only ACME challenges are served. Fix DNS/network and re-run the installer."
    write_nginx
    nginx -t
    systemctl reload nginx
  fi
}

setup_firewall() {
  [[ $FIREWALL -eq 1 ]] || { note "Firewall step skipped (--no-firewall)."; return 0; }
  ask_yes "Enable the ufw firewall (SSH, 80, 443 and the WireGuard port 51820/udp)?" || { note "Firewall left unchanged."; return 0; }
  local sshp
  sshp=$(sshd -T 2>/dev/null | awk '/^port /{print $2; exit}' || true); sshp=${sshp:-22}
  ufw allow "$sshp/tcp"; ufw allow 80/tcp; ufw allow 443/tcp; ufw allow 51820/udp
  ufw --force enable
  note "ufw enabled (SSH port $sshp kept open). If your hosting panel has its own firewall, open the same ports there."
}

final_report() {
  sleep 4
  say "Result"
  if curl -fsS --max-time 8 http://127.0.0.1:8000/health >/dev/null 2>&1; then note "Web service answers on 127.0.0.1:8000"; else warn "The web service did not answer yet: journalctl -u wifiyar-web -n 50"; fi
  systemctl is-active --quiet wifiyar-worker && note "Worker is running" || warn "Worker is not running: journalctl -u wifiyar-worker -n 50"
  if [[ $CERT_OK -eq 1 ]]; then
    note "Panel:  https://$PORTAL/admin/login"
    [[ -n $SITE ]] && note "Site:   https://$SITE"
  else
    warn "Panel and site are intentionally unavailable until HTTPS is issued; HTTP application routes return 503."
  fi
  cat <<EOF

NEXT STEPS
  1) Back up the MASTER_KEY and SECRET_KEY lines of $ENV_FILE somewhere OFF this server. Without MASTER_KEY the router
     password cannot be recovered; without SECRET_KEY every unsold token and voucher login stops working after a restore.
  2) Connect the cafe router:   sudo bash deploy/setup-wireguard.sh
  3) Online payment / bot: edit $ENV_FILE (uncomment the lines, never share the values), then
         sudo systemctl restart wifiyar-web wifiyar-worker
  4) Keep a copy of the backups OFF this server: set BACKUP_COPY_DIR or BACKUP_COPY_CMD in $ENV_FILE (see
     docs/SERVER_INSTALL_FA.md). The panel warns about it every day until you do.
EOF
  if [[ $CERT_OK -ne 1 ]]; then
    warn "After DNS points to this server and port 80/443 are reachable, re-run the installer to retry HTTPS issuance."
  fi
}

main() {
  parse_args "$@"
  [[ $EUID -eq 0 ]] || die "Run as root:  sudo bash deploy/install-server.sh"
  command -v apt-get >/dev/null || die "This installer supports Ubuntu/Debian (apt) only."
  trap 'printf "\n\033[1;31mFailed near line %s: %s\033[0m\nFix the cause and run the script again - it is safe to re-run.\n" "$LINENO" "$BASH_COMMAND" >&2' ERR
  collect_inputs
  say "Checking DNS";               check_dns
  say "Installing system packages"; install_packages
  say "Creating the service user";  create_user
  say "Copying the application";    deploy_code
  say "Python environment";         setup_venv
  say "Settings and secret keys";   write_env; fix_env_perms
  say "Website config";             patch_site
  say "Database";                   init_db; create_owner
  say "Services";                   install_services
  say "Web server (nginx)";         write_nginx; enable_nginx
  say "HTTPS certificate";          get_cert
  say "Firewall";                   setup_firewall
  final_report
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then main "$@"; fi
\n'
  fi
  local server_names=$PORTAL
  [[ -n $SITE ]] && server_names+=" $SITE"
  local acme_loc=$'  location ^~ /.well-known/acme-challenge/ {\n    root $ACME_ROOT;\n    default_type text/plain;\n    try_files $uri =404;\n  }\n'
  if [[ $CERT_OK -ne 1 ]]; then
    # Until a certificate is installed, port 80 serves ACME challenges only.
    cat > "$f" <<EOF
# Generated by install-server.sh. Application routes stay closed until HTTPS is ready.
server {
  listen 80;
  server_name $server_names;
$acme_loc
  location / { return 503; }
}
EOF
  else
    local proxy_conf=$'    proxy_pass http://127.0.0.1:8000;\n    proxy_set_header Host $host;\n    proxy_set_header X-Forwarded-For $remote_addr;\n    proxy_set_header X-Forwarded-Proto $scheme;\n'
    cat > "$f" <<EOF
# Generated by install-server.sh. All application traffic is served over HTTPS.
log_format wifiyar_noquery '\$remote_addr - [\$time_local] "\$request_method \$uri" \$status \$body_bytes_sent "\$http_user_agent"';
server {
  listen 80;
  server_name $server_names;
$acme_loc
  location / { return 301 https://\$host\$request_uri; }
}
server {
  listen 443 ssl;
  server_name $PORTAL;
  ssl_certificate /etc/letsencrypt/live/$PORTAL/fullchain.pem;
  ssl_certificate_key /etc/letsencrypt/live/$PORTAL/privkey.pem;
  include /etc/letsencrypt/options-ssl-nginx.conf;
  ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
  client_max_body_size 1m;
  access_log /var/log/nginx/wifiyar.access.log wifiyar_noquery;
  location /static/ { alias $APP_DIR/wifiyar/web/static/; expires 7d; }
  location /admin {
${access_lines}    deny all;
${proxy_conf}  }
  location /api/v1/auth/ {
${access_lines}    deny all;
${proxy_conf}  }
  location / {
${proxy_conf}  }
}
EOF
    if [[ -n $SITE ]]; then
      cat >> "$f" <<EOF

server {
  listen 443 ssl;
  server_name $SITE;
  ssl_certificate /etc/letsencrypt/live/$PORTAL/fullchain.pem;
  ssl_certificate_key /etc/letsencrypt/live/$PORTAL/privkey.pem;
  include /etc/letsencrypt/options-ssl-nginx.conf;
  ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;
  root $APP_DIR/site/pi-cafe-reservation;
  index index.html;
  add_header X-Content-Type-Options nosniff always;
  add_header Referrer-Policy no-referrer always;
  location / { try_files \$uri \$uri/ =404; }
}
EOF
    fi
  fi
  ln -sf "$f" "$NGINX_ENABLED/wifiyar"
}

enable_nginx() {
  rm -f "$NGINX_ENABLED/default"
  nginx -t
  systemctl enable --now nginx
  systemctl reload nginx
}

get_cert() {
  local args=(-d "$PORTAL")
  [[ -n $SITE ]] && args+=(-d "$SITE")
  if certbot --nginx --non-interactive --agree-tos -m "$EMAIL" --redirect "${args[@]}"; then
    CERT_OK=1
    write_nginx
    nginx -t
    systemctl reload nginx
  else
    CERT_OK=0
    warn "The HTTPS certificate could not be issued (DNS not ready, or Let's Encrypt unreachable from this server)."
    warn "HTTP application access remains blocked; only ACME challenges are served. Fix DNS/network and re-run the installer."
    write_nginx
    nginx -t
    systemctl reload nginx
  fi
}

setup_firewall() {
  [[ $FIREWALL -eq 1 ]] || { note "Firewall step skipped (--no-firewall)."; return 0; }
  ask_yes "Enable the ufw firewall (SSH, 80, 443 and the WireGuard port 51820/udp)?" || { note "Firewall left unchanged."; return 0; }
  local sshp
  sshp=$(sshd -T 2>/dev/null | awk '/^port /{print $2; exit}' || true); sshp=${sshp:-22}
  ufw allow "$sshp/tcp"; ufw allow 80/tcp; ufw allow 443/tcp; ufw allow 51820/udp
  ufw --force enable
  note "ufw enabled (SSH port $sshp kept open). If your hosting panel has its own firewall, open the same ports there."
}

final_report() {
  sleep 4
  say "Result"
  if curl -fsS --max-time 8 http://127.0.0.1:8000/health >/dev/null 2>&1; then note "Web service answers on 127.0.0.1:8000"; else warn "The web service did not answer yet: journalctl -u wifiyar-web -n 50"; fi
  systemctl is-active --quiet wifiyar-worker && note "Worker is running" || warn "Worker is not running: journalctl -u wifiyar-worker -n 50"
  if [[ $CERT_OK -eq 1 ]]; then
    note "Panel:  https://$PORTAL/admin/login"
    [[ -n $SITE ]] && note "Site:   https://$SITE"
  else
    warn "Panel and site are intentionally unavailable until HTTPS is issued; HTTP application routes return 503."
  fi
  cat <<EOF

NEXT STEPS
  1) Back up the MASTER_KEY and SECRET_KEY lines of $ENV_FILE somewhere OFF this server. Without MASTER_KEY the router
     password cannot be recovered; without SECRET_KEY every unsold token and voucher login stops working after a restore.
  2) Connect the cafe router:   sudo bash deploy/setup-wireguard.sh
  3) Online payment / bot: edit $ENV_FILE (uncomment the lines, never share the values), then
         sudo systemctl restart wifiyar-web wifiyar-worker
  4) Keep a copy of the backups OFF this server: set BACKUP_COPY_DIR or BACKUP_COPY_CMD in $ENV_FILE (see
     docs/SERVER_INSTALL_FA.md). The panel warns about it every day until you do.
EOF
  if [[ $CERT_OK -ne 1 ]]; then
    warn "After DNS points to this server and port 80/443 are reachable, re-run the installer to retry HTTPS issuance."
  fi
}

main() {
  parse_args "$@"
  [[ $EUID -eq 0 ]] || die "Run as root:  sudo bash deploy/install-server.sh"
  command -v apt-get >/dev/null || die "This installer supports Ubuntu/Debian (apt) only."
  trap 'printf "\n\033[1;31mFailed near line %s: %s\033[0m\nFix the cause and run the script again - it is safe to re-run.\n" "$LINENO" "$BASH_COMMAND" >&2' ERR
  collect_inputs
  say "Checking DNS";               check_dns
  say "Installing system packages"; install_packages
  say "Creating the service user";  create_user
  say "Copying the application";    deploy_code
  say "Python environment";         setup_venv
  say "Settings and secret keys";   write_env; fix_env_perms
  say "Website config";             patch_site
  say "Database";                   init_db; create_owner
  say "Services";                   install_services
  say "Web server (nginx)";         write_nginx; enable_nginx
  say "HTTPS certificate";          get_cert
  say "Firewall";                   setup_firewall
  final_report
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then main "$@"; fi
