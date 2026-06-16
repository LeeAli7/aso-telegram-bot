"""Check if bot responds."""
import re, json, urllib.request

with open(r'C:\Users\muham\Desktop\HermesProjects\z-isxod-bot-mirror\.env') as f:
    for line in f:
        m = re.match(r'BOT_TOKEN=(.+)', line.strip())
        if m:
            tok = m.group(1)
            break

# Send /start to the bot
data = json.dumps({'chat_id': 7311515527, 'text': '/start'}).encode()
req = urllib.request.Request(
    f'https://api.telegram.org/bot{tok}/sendMessage',
    data=data,
    headers={'Content-Type': 'application/json'}
)
r = urllib.request.urlopen(req, timeout=10)
print('Result:', json.loads(r.read()))
