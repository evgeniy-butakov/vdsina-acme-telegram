#!/usr/bin/env bash
set -euo pipefail

: "${CERT_DOMAIN:=*.example.com}"
: "${CERT_EMAIL:?Need CERT_EMAIL in .env}"
: "${TELEGRAM_CHAT_ID:?Need TELEGRAM_CHAT_ID in .env}"
: "${TELEGRAM_BOT_TOKEN:?Need TELEGRAM_BOT_TOKEN in .env}"
: "${NOTIFY_ON_START:=1}"

BASE_DOMAIN="${CERT_DOMAIN#*.}"
LIVE_DIR="/etc/letsencrypt/live/${BASE_DOMAIN}"
START_NOTICE_SENTINEL="/etc/letsencrypt/.start_notice_sent"

python /app/notify.py "🚀 Container started: telegram check for ${CERT_DOMAIN}" ||   echo "[WARN] Telegram notifications are not delivered. Check TELEGRAM_* vars." >&2

if [[ ! -f "${LIVE_DIR}/fullchain.pem" ]]; then
  if [[ -n "${ACME_STAGING:-}" ]]; then ACME_FLAG="--test-cert"; else ACME_FLAG=""; fi

  certbot certonly     --manual --preferred-challenges dns     --manual-auth-hook "python /app/dns_hook.py present"     --manual-cleanup-hook "python /app/dns_hook.py cleanup"     --agree-tos -m "${CERT_EMAIL}" -d "${CERT_DOMAIN}"     --non-interactive ${ACME_FLAG}

  python /app/notify.py "✅ Certificate issued for ${CERT_DOMAIN}.\nPath: ${LIVE_DIR}" || true
  touch "$START_NOTICE_SENTINEL"
else
  if [[ "$NOTIFY_ON_START" = "1" && ! -f "$START_NOTICE_SENTINEL" ]]; then
    python /app/notify.py "Certificate already exists for ${CERT_DOMAIN}. Auto-renew is active." || true
    touch "$START_NOTICE_SENTINEL"
  fi
fi

{
  echo "export CERT_DOMAIN='${CERT_DOMAIN}'"
  echo "export CERT_EMAIL='${CERT_EMAIL}'"
  echo "export TELEGRAM_BOT_TOKEN='${TELEGRAM_BOT_TOKEN}'"
  echo "export TELEGRAM_CHAT_ID='${TELEGRAM_CHAT_ID}'"
  echo "export VDSINA_TOKEN='${VDSINA_TOKEN:-}'"
  echo "export VDSINA_EMAIL='${VDSINA_EMAIL:-}'"
  echo "export VDSINA_PASSWORD='${VDSINA_PASSWORD:-}'"
  echo "export VDSINA_API_BASE='${VDSINA_API_BASE:-https://userapi.vdsina.ru}'"
  echo "export DNS_PROPAGATION_SLEEP='${DNS_PROPAGATION_SLEEP:-30}'"
  echo "export ACME_STAGING='${ACME_STAGING:-}'"
  echo "export DNS_CLEAN_ALL='${DNS_CLEAN_ALL:-0}'"
  echo "export DNS_POLL_TIMEOUT='${DNS_POLL_TIMEOUT:-120}'"
  echo "export DNS_POLL_INTERVAL='${DNS_POLL_INTERVAL:-2}'"
  echo "export DNS_POLL_REQUIRE_ALL='${DNS_POLL_REQUIRE_ALL:-0}'"
  echo "export VDSINA_NS='${VDSINA_NS:-}'"
} > /app/env.sh

crontab /app/crontab.txt
exec cron -f
