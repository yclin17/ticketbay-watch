#!/usr/bin/env python3
"""Watch Ticketbay Global for matching listings and notify.

Uses the site's public JSON API (the same one the product page calls).
Run it from cron/launchd every few minutes. Standard library only.
Set LINE_CHANNEL_TOKEN and LINE_USER_ID to enable LINE push notifications.
"""

import json
import os
import subprocess
import sys
import urllib.request

API = "https://api.ticketbayglobal.com/public/products/pages"
CATEGORY_ID = 6815
MIN_QTY = 2
DATES = ["2026-12-18", "2026-12-19"]
SEAT_NUMBER_TYPE = "ROW"
NTFY_TOPIC = "wave_to_earth_notifier"
LINE_CHANNEL_TOKEN = os.environ.get("LINE_CHANNEL_TOKEN")
LINE_USER_ID = os.environ.get("LINE_USER_ID")
PAGE_URL = f"https://www.ticketbayglobal.com/en/product/{CATEGORY_ID}"


def fetch_all():
    items, page = [], 0
    while True:
        body = json.dumps(
            {"category_id": CATEGORY_ID, "page": page, "size": 100}
        ).encode()
        req = urllib.request.Request(
            API,
            data=body,
            method="POST",
            headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.load(r)["data"]
        items += data["content"]
        if data.get("last", True):
            return items
        page += 1


def matches(x):
    if x["sale_quantity"] < MIN_QTY:
        return False
    if DATES and not any(x["perform_date"].startswith(d) for d in DATES):
        return False
    return x.get("seat_number_type") == SEAT_NUMBER_TYPE


def notify(title, msg):
    script = (
        "on run argv\ndisplay notification (item 1 of argv) with title (item 2 of argv)"
        ' sound name "Glass"\nend run'
    )
    if sys.platform == "darwin":
        subprocess.run(["osascript", "-e", script, msg, title], check=False)
    notify_line(title, msg)

    # print(f"Sent to {NTFY_TOPIC}...")
    # if NTFY_TOPIC:
    #     # JSON publish: HTTP headers can't carry Chinese, so the title goes in the body
    #     body = json.dumps(
    #         {"topic": NTFY_TOPIC, "title": title, "message": msg, "click": PAGE_URL},
    #         ensure_ascii=False,
    #     ).encode()
    #     req = urllib.request.Request(
    #         "https://ntfy.sh/", data=body, headers={"Content-Type": "application/json"}
    #     )
    #     urllib.request.urlopen(req, timeout=20)
    #     print(f"Sent to {NTFY_TOPIC}...")


def notify_line(title, msg):
    if not LINE_CHANNEL_TOKEN and not LINE_USER_ID:
        print("LINE notification skipped; LINE credentials are not configured.")
        return
    if not LINE_CHANNEL_TOKEN or not LINE_USER_ID:
        raise ValueError("Set both LINE_CHANNEL_TOKEN and LINE_USER_ID.")

    body = json.dumps(
        {
            "to": f"{LINE_USER_ID}",
            "messages": [{"type": "text", "text": f"{title}\n{msg}"}],
        },
        ensure_ascii=False,
    ).encode()
    req = urllib.request.Request(
        "https://api.line.me/v2/bot/message/push",
        data=body,
        headers={
            "Authorization": f"Bearer {LINE_CHANNEL_TOKEN}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=20):
        pass
    print("Sent LINE notification.")


def summarize(items):
    """List each matching seller's quantity and adjacent-seat status."""
    by_date = {}
    for x in items:
        if not matches(x):
            continue
        date = x["perform_date"][:10]
        by_date.setdefault(date, []).append(x)
    lines = []
    seller_index = 1
    for date in sorted(by_date):
        lines.append(f"{date}：")
        for item in by_date[date]:
            status = "相鄰座位" if item.get("is_together") == "YES" else "不相鄰座位"
            lines.append(
                f"- 賣家 {seller_index}："
                f"有 {item['sale_quantity']} 張票（{status}）"
            )
            seller_index += 1
    return "\n".join(lines) or f"目前沒有符合條件的 {MIN_QTY} 張以上座位票券。"


def main():
    items = fetch_all()
    hits = [x for x in items if matches(x)]
    greeting = "哈囉老師與恩恩，"
    summary = summarize(hits)
    if hits and not "不相鄰座位" in summary:
        title = "🎉 找到符合條件的票了！"
    else:
        title = "🔈 票券通知來囉！"

    msg = f"{greeting}\n\n以下是當前售票情況：\n{summary}\n\n----\n🔗購票網址\n{PAGE_URL}"
    notify(title, msg)


if __name__ == "__main__":
    main()
