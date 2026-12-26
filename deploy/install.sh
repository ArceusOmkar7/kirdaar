#!/usr/bin/env bash
# Puts Kirdaar on a Debian or Ubuntu machine that already runs nginx, next to whatever else is there.
#
#   curl -fsSL https://raw.githubusercontent.com/ArceusOmkar7/kirdaar/main/deploy/install.sh -o kirdaar.sh
#   sudo bash kirdaar.sh kirdaar.example.com
#
# It adds: the user "kirdaar", /opt/kirdaar, /etc/kirdaar.env (your key, readable by root only), two services,
# and one nginx site. Nothing that exists is changed. Safe to run again.
set -euo pipefail

DOMAIN=${1:-}
PORT=${PORT:-8090}
REPO=${REPO:-https://github.com/ArceusOmkar7/kirdaar.git}
HOME_DIR=/opt/kirdaar
KEYS=/etc/kirdaar.env
SITE=/etc/nginx/sites-available/kirdaar

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
stop() { printf '\n\033[31mStopped: %s\033[0m\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || stop "please run it with sudo."
[[ $DOMAIN =~ ^[a-z0-9-]+(\.[a-z0-9-]+)+$ ]] || stop "give the address, for example: sudo bash kirdaar.sh kirdaar.example.com"

say "1. Checking, before anything is changed"
command -v nginx >/dev/null || stop "nginx isn't installed here."
nginx -t 2>/dev/null || stop "nginx already has a problem in its settings. Run 'sudo nginx -t' to see it."
if [[ ! -e $SITE ]] && nginx -T 2>/dev/null | grep -oE 'server_name[^;]*' | tr -s ' ' '\n' | grep -qxF "$DOMAIN"; then
  stop "nginx already serves $DOMAIN for something else."
fi
if ! systemctl is-active --quiet kirdaar && ss -ltnH "sport = :$PORT" | grep -q .; then
  stop "port $PORT is in use. Choose another: sudo PORT=8095 bash kirdaar.sh $DOMAIN"
fi
mine=$(curl -s -m 5 -H Metadata-Flavor:Google http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip || true)
points=$(getent ahostsv4 "$DOMAIN" | awk '{print $1; exit}' || true)
if [[ -z $points ]]; then
  stop "$DOMAIN doesn't exist yet. Where your domain's DNS is managed, add an A record: name '${DOMAIN%%.*}', value '${mine:-the address of this machine}'. Wait a few minutes, then run this again."
fi
[[ -z $mine || $points == "$mine" ]] || echo "Note: $DOMAIN points to $points and this machine is $mine. That's fine behind Cloudflare; otherwise fix the DNS record."
free=$(awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo)
echo "Memory free: ${free} MB (Kirdaar uses about 100)."
((free > 200)) || stop "there is too little free memory, and your other sites could suffer."

say "2. Installing"
apt-get update -q >/dev/null
apt-get install -y -q git python3-venv >/dev/null
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || stop "Python 3.10 or newer is needed."
id kirdaar >/dev/null 2>&1 || useradd --system --home-dir "$HOME_DIR" --shell /usr/sbin/nologin kirdaar
install -d -o kirdaar -g kirdaar "$HOME_DIR"
as() { runuser -u kirdaar -- env HOME="$HOME_DIR" "$@"; }
[[ -d $HOME_DIR/app/.git ]] || as git clone -q --depth 1 "$REPO" "$HOME_DIR/app"
[[ -d $HOME_DIR/venv ]] || as python3 -m venv "$HOME_DIR/venv"
as "$HOME_DIR/venv/bin/pip" install -q --disable-pip-version-check --no-cache-dir -r "$HOME_DIR/app/requirements.txt"

if [[ ! -s $KEYS ]]; then
  say "3. Your Sarvam key"
  echo "Paste it and press Enter. Nothing shows as you type, and it stays on this machine."
  read -rs key </dev/tty
  [[ ${#key} -ge 10 && $key != *[[:space:]]* ]] || stop "that doesn't look like a key. Run this again."
  (umask 077; printf 'SARVAM_API_KEY=%s\nKIRDAAR_DAILY_RUPEES=%s\n' "$key" "${DAILY:-60}" >"$KEYS")
  unset key
fi

say "4. Starting it, now and whenever the machine starts"
cat >/etc/systemd/system/kirdaar.service <<UNIT
[Unit]
Description=Kirdaar
After=network-online.target
Wants=network-online.target

[Service]
User=kirdaar
WorkingDirectory=$HOME_DIR/app
EnvironmentFile=$KEYS
ExecStart=$HOME_DIR/venv/bin/python -m uvicorn kirdaar.server:app --host 127.0.0.1 --port $PORT
Restart=always
RestartSec=3
MemoryMax=500M
NoNewPrivileges=true
PrivateTmp=true
ProtectHome=true
ProtectSystem=full

[Install]
WantedBy=multi-user.target
UNIT
# New commits on main go live by themselves, within five minutes.
cat >/usr/local/sbin/kirdaar-update <<UPDATE
#!/usr/bin/env bash
set -euo pipefail
as() { runuser -u kirdaar -- env HOME=$HOME_DIR "\$@"; }
cd $HOME_DIR/app
as git fetch -q --depth 1 origin main
[[ \$(as git rev-parse HEAD) != \$(as git rev-parse FETCH_HEAD) ]] || exit 0
as git reset -q --hard FETCH_HEAD
as $HOME_DIR/venv/bin/pip install -q --disable-pip-version-check --no-cache-dir -r requirements.txt
systemctl restart kirdaar
echo "Now at \$(as git log -1 --format='%h %s')"
UPDATE
chmod 755 /usr/local/sbin/kirdaar-update
cat >/etc/systemd/system/kirdaar-update.service <<UNIT
[Unit]
Description=Fetch the latest Kirdaar
After=network-online.target

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/kirdaar-update
UNIT
cat >/etc/systemd/system/kirdaar-update.timer <<UNIT
[Unit]
Description=Look for a newer Kirdaar

[Timer]
OnBootSec=2min
OnUnitActiveSec=5min

[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable -q kirdaar kirdaar-update.timer
systemctl restart kirdaar kirdaar-update.timer
for _ in $(seq 30); do curl -fs -m 2 "http://127.0.0.1:$PORT/api/health" >/dev/null && break; sleep 1; done
curl -fs -m 2 "http://127.0.0.1:$PORT/api/health" >/dev/null || stop "it didn't start. See why with: sudo journalctl -u kirdaar -n 40"

say "5. Giving it its address"
if [[ ! -e $SITE ]]; then
  v6=""
  grep -qs . /proc/net/if_inet6 && v6="listen [::]:80;"
  cat >"$SITE" <<NGINX
server {
    listen 80;
    $v6
    server_name $DOMAIN;

    client_max_body_size 40m;  # books, and what is known about their people
    gzip on;
    gzip_proxied any;
    gzip_types text/css application/javascript text/javascript application/json image/svg+xml;

    location / {
        proxy_pass http://127.0.0.1:$PORT;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-For \$remote_addr;  # replaced, not added to: daily limits are counted by it
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_buffering off;  # the voice is sent as it is made
        proxy_read_timeout 120s;
    }
}
NGINX
  ln -sf "$SITE" /etc/nginx/sites-enabled/kirdaar
  if ! why=$(nginx -t 2>&1); then
    echo "$why"
    rm -f /etc/nginx/sites-enabled/kirdaar "$SITE"
    stop "nginx didn't accept the new site, so it was taken out again. Your other sites are untouched."
  fi
  systemctl reload nginx
fi
command -v certbot >/dev/null || apt-get install -y -q certbot python3-certbot-nginx >/dev/null
who=(--register-unsafely-without-email)
[[ -z $(ls -A /etc/letsencrypt/accounts 2>/dev/null) ]] || who=()
certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --redirect --keep-until-expiring "${who[@]}" \
  || stop "Kirdaar is running, but the https certificate failed (the microphone needs it). The lines above say why."

say "Done: https://$DOMAIN"
