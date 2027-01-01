import os
import json
from datetime import datetime, timedelta, timezone
import requests

FEED_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
NTFY_TOPIC = os.getenv("NTFY_TOPIC")
CURRENCIES = {"USD", "EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "NZD"}
ALERT_MINUTES_BEFORE = 15
SENT_KEYS_FILE = "sent_alerts.json"


def load_sent():
    if os.path.exists(SENT_KEYS_FILE):
        with open(SENT_KEYS_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()


def save_sent(sent_set):
    with open(SENT_KEYS_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(sent_set), f)

def send_ntfy(message: str, title: str = "Forex Factory", priority: str = "5"):
    if not NTFY_TOPIC:
        print("NTFY_TOPIC not set, skipping ntfy alert.")
        return
    try:
        requests.post(
            f"https://ntfy.sh/{NTFY_TOPIC}",
            data=message.encode("utf-8"),
            headers={
                "Title": title,
                "Priority": priority,
                "Tags": "rotating_light",
            },
            timeout=10,
        )
    except Exception as e:
        print(f"ntfy error: {e}")
def send_telegram(text: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    chat_ids = [cid.strip() for cid in str(CHAT_ID).split(",") if cid.strip()]

    if not chat_ids:
        raise ValueError("CHAT_ID is empty; add at least one numeric Telegram chat ID.")

    failures = []
    for cid in chat_ids:
        resp = requests.post(url, json={"chat_id": cid, "text": text}, timeout=15)
        if not resp.ok:
            failures.append(f"{cid}: HTTP {resp.status_code} ({resp.text})")

    if failures:
        raise RuntimeError("Failed to send Telegram alert to: " + "; ".join(failures))


def run():
    resp = requests.get(FEED_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    resp.raise_for_status()
    events = resp.json()

    now_utc = datetime.now(timezone.utc)
    sent = load_sent()
    changed = False

    for ev in events:
        if ev.get("impact") != "High":
            continue
        ccy = ev.get("country", "")
        if ccy not in CURRENCIES:
            continue

        raw_date = ev.get("date")
        if not raw_date:
            continue

        ev_utc = datetime.fromisoformat(raw_date).astimezone(timezone.utc)
        alert_time = ev_utc - timedelta(minutes=ALERT_MINUTES_BEFORE)
        key = f"{ccy}|{ev.get('title', 'Event')}|{ev_utc.isoformat()}"

        if key in sent:
            continue

        if alert_time <= now_utc < ev_utc:
            mins_left = max(0, int((ev_utc - now_utc).total_seconds() // 60))
            wat_time = ev_utc.astimezone(timezone(timedelta(hours=1)))
            msg = (
                f"RED FOLDER IN ~{mins_left}m\n"
                f"{ccy}: {ev.get('title', 'Event')}\n"
                f"Release: {wat_time.strftime('%a %H:%M WAT')}\n"
                f"Forecast: {ev.get('forecast') or '-'} | Prev: {ev.get('previous') or '-'}"
            )
            send_telegram(msg)
            send_ntfy(msg)
            sent.add(key)
            changed = True

    if changed:
        save_sent(sent)


if __name__ == "__main__":
    run()
