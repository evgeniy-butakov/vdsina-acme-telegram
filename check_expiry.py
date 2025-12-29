#!/usr/bin/env python3
import os, subprocess, datetime, sys, requests

CERT_DOMAIN = os.environ.get("CERT_DOMAIN", "*.example.com")
BASE_DOMAIN = CERT_DOMAIN[2:] if CERT_DOMAIN.startswith("*.") else CERT_DOMAIN
LIVE_DIR = f"/etc/letsencrypt/live/{BASE_DOMAIN}"
CERT_PATH = f"{LIVE_DIR}/cert.pem"

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

def notify(txt: str):
    requests.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                  json={"chat_id": CHAT_ID, "text": txt, "disable_web_page_preview": True}, timeout=15)

def get_days_left(path: str) -> int:
    out = subprocess.check_output(["openssl", "x509", "-enddate", "-noout", "-in", path], text=True).strip()
    _, val = out.split("=", 1)
    expires = datetime.datetime.strptime(val, "%b %d %H:%M:%S %Y %Z")
    now = datetime.datetime.utcnow()
    return (expires - now).days

def main():
    if not os.path.exists(CERT_PATH):
        return
    days = get_days_left(CERT_PATH)
    if days <= 7:
        notify(f"⏰ Warning: certificate for {BASE_DOMAIN} expires in {days} day(s).")
    print(f"[check_expiry] {BASE_DOMAIN}: {days} days left", file=sys.stderr)

if __name__ == "__main__":
    main()
