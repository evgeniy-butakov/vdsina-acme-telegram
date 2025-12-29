#!/usr/bin/env python3
import os, sys, requests

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

def send(msg: str):
    r = requests.post(
        f"https://api.telegram.org/bot{TOKEN}/sendMessage",
        json={"chat_id": CHAT_ID, "text": msg, "disable_web_page_preview": True},
        timeout=15,
    )
    try:
        data = r.json()
    except Exception:
        data = None
    if r.status_code != 200 or not data or not data.get("ok", False):
        raise SystemExit(f"Telegram send failed: status={r.status_code}, body={r.text}")

if __name__ == "__main__":
    text = sys.argv[1] if len(sys.argv) > 1 else "(empty message)"
    try:
        send(text)
        print("telegram: ok")
    except Exception as e:
        print(f"telegram error: {e}", file=sys.stderr)
        sys.exit(1)
