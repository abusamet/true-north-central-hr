#!/usr/bin/env bash
# Install or update True North Central HR on an OVHcloud VPS or Public Cloud instance (Ubuntu 24.04 or Debian 12).
#   sudo ./deploy/install.sh hr.example.com admin@example.com
# Run it again after `git pull` to update. An update takes a backup first and keeps the data and settings.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run this with sudo."; exit 1; }
[ $# = 2 ] || { echo "Usage: sudo $0 <domain> <admin email>"; exit 1; }
domain=$1 admin=$2 app=/opt/true-north-central-hr env=/etc/tnhr.env
[[ $domain =~ ^[A-Za-z0-9.-]+$ && $admin =~ ^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$ ]] || { echo "Check the domain and the email address."; exit 1; }
src=$(cd "$(dirname "$0")/.." && pwd)

apt-get update -q && apt-get install -yq python3 caddy rsync curl
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "Python 3.11 or newer is needed."; exit 1; }
id tnhr >/dev/null 2>&1 || useradd --system --home /var/lib/tnhr --shell /usr/sbin/nologin tnhr
cp "$src"/deploy/tnhr*.service "$src"/deploy/tnhr*.timer /etc/systemd/system/ && systemctl daemon-reload

first=""
if [ ! -f "$env" ]; then
  first=$(python3 -c 'import secrets; print(secrets.token_urlsafe(15))')
  (umask 077; cat > "$env" <<EOF
TNHR_HOST=127.0.0.1
TNHR_PORT=8801
TNHR_DB=/var/lib/tnhr/data.sqlite3
TNHR_PUBLIC_URL=https://$domain
TNHR_TRUST_PROXY=1
TNHR_AUTOMATION=1
TNHR_DEMO=0
TNHR_ADMIN_EMAIL=$admin
TNHR_ADMIN_PASSWORD=$first
EOF
  )
elif systemctl is-active -q tnhr; then
  systemctl start tnhr-backup.service   # stops here if the backup fails
fi

rsync -a --delete --exclude .git --exclude '*.sqlite3*' --exclude __pycache__ "$src"/ "$app"/
chown -R root:root "$app" && chmod -R a+rX "$app"
systemctl enable -q tnhr tnhr-backup.timer && systemctl restart tnhr && systemctl start tnhr-backup.timer

mkdir -p /etc/caddy/sites
grep -qxF 'import sites/*' /etc/caddy/Caddyfile || { cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.before-tnhr; echo 'import sites/*' >> /etc/caddy/Caddyfile; }
cat > /etc/caddy/sites/tnhr <<EOF
$domain {
	header Strict-Transport-Security "max-age=31536000"
	reverse_proxy 127.0.0.1:8801
}
EOF
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null && systemctl reload-or-restart caddy

for _ in $(seq 20); do curl -fs http://127.0.0.1:8801/api/health && ok=1 && break; sleep 1; done; echo
[ "${ok:-}" ] || { journalctl -u tnhr -n 30 --no-pager; exit 1; }
if [ "$first" ]; then
  sed -i 's/^TNHR_ADMIN_PASSWORD=.*/TNHR_ADMIN_PASSWORD=/' "$env"   # used once; the database now holds only its hash
  echo "First sign-in at https://$domain/#/login : $admin / $first (you must change it at once; it is not shown again)"
fi
echo "Done: https://$domain"
