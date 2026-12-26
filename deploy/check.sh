#!/usr/bin/env bash
# Says why the https address might not work. Only reads; prints settings and file names, never keys.
#   sudo bash check.sh kirdaar.example.com [another-site.example.com]
set -uo pipefail
[[ $EUID -eq 0 ]] || { echo "Please run it with sudo."; exit 1; }
[[ $# -gt 0 ]] || { echo "Give the address, for example: sudo bash check.sh kirdaar.example.com"; exit 1; }

hello() { # address, then options for openssl
  local got
  got=$(timeout 8 openssl s_client -connect 127.0.0.1:443 -servername "$@" </dev/null 2>&1)
  grep -m1 'subject=' <<<"$got" || echo "no certificate"
  grep -oE 'New, [^,]+, Cipher is .*|alert [a-z ]+|unrecognized name|unexpected eof.*|errno=.*' <<<"$got" | sort -u | head -4
}
for site in "$@"; do
  echo "== $site"
  hello "$site"
  echo "-- TLS 1.2 only"; hello "$site" -tls1_2 | tail -n +2
  live=/etc/letsencrypt/live/$site/fullchain.pem
  [[ -e $live ]] && openssl x509 -in "$live" -noout -text | grep -m1 'Public Key Algorithm'
done
echo "== app";  curl -s -m 4 "http://127.0.0.1:${PORT:-8090}/api/health" || echo "not answering"; echo
echo "== nginx $(nginx -v 2>&1 | grep -oE '[0-9.]+' | head -1), up since $(ps -o lstart= -C nginx | head -1)"
nginx -T 2>/dev/null | grep -E '^# configuration file .*(sites|conf\.d)|^\s*(listen|server_name|include /etc|ssl_(protocols|ciphers|ecdh_curve|reject_handshake|verify_client|certificate|client_certificate|conf_command))\b' | grep -v '^\s*#[^ ]' | sed -E 's/^\s+/  /' | cut -c1-110
echo "== log"; tail -n 6 /var/log/nginx/error.log | cut -c1-220
