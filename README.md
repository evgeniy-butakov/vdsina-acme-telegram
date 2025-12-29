# acme-vdsina-telegram

Dockerized Let's Encrypt (ACME) DNS-01 (manual) for VDSina DNS + Telegram alerts.

## Features
- Python hooks create/cleanup TXT `_acme-challenge` via VDSina API
- Poll authoritative NS (not public resolvers) to minimize wait time
- Certs stored on host under `./certs`
- Auto-renew via cron (03:15), daily expiry check (09:00) with 7-day warning
- Robust cleanup (quotes/FQDN/multi-TXT), retries with backoff for VDSina API
- Strict Telegram notifications (errors visible in logs)

## Quick start
```bash
git clone <your-repo>.git
cd acme-vdsina-telegram
mkdir -p certs
cp .env.example .env
# Edit .env (no quotes). For production leave ACME_STAGING commented.

docker compose up -d --build
docker logs -f acme-dns-telegram
```

## Files
- `docker-compose.yml`, `Dockerfile`
- `run.sh` — first issue + cron; start sentinel to avoid spam
- `dns_hook.py` — VDSina API hook (present/cleanup) with NS polling + retries
- `notify.py`, `deploy_hook.sh`, `check_expiry.py`, `crontab.txt`
- `.env.example`, `.gitignore`, `README.md`

## Switching staging->prod
1. Remove `ACME_STAGING` from `.env`
2. Delete staging lineage on host:
   ```bash
   rm -rf certs/live/example.com certs/archive/example.com certs/renewal/example.com.conf
   ```
3. `docker compose up -d --build`

## Useful
```bash
# Cron entries inside container
docker compose exec -T acme-dns-telegram crontab -l

# Manual Telegram test
docker compose exec -T acme-dns-telegram python /app/notify.py "ping"

# Expiry info from host
openssl x509 -noout -issuer -enddate -in certs/live/example.com/cert.pem
```
