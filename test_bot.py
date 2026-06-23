"""
Sanity check: test if the bot responds to /start.
Usage: BOT_TOKEN=xxx python3 test_bot.py
"""
import os, json, urllib.request

token = os.environ.get("BOT_TOKEN")
if not token:
    print("Error: set BOT_TOKEN env var first")
    exit(1)

data = json.dumps({"chat_id": os.environ.get("TEST_CHAT_ID", "0"), "text": "/start"}).encode()
req = urllib.request.Request(
    f"https://api.telegram.org/bot{token}/sendMessage",
    data=data,
    headers={"Content-Type": "application/json"},
)
r = urllib.request.urlopen(req, timeout=10)
print("Result:", json.loads(r.read()))
