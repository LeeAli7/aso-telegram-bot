import re
from collections import Counter

with open("services/translations.py", "r", encoding="utf-8") as f:
    content = f.read()

# Split into RU and EN sections
ru_match = re.search(r'"ru":\s*\{', content)
en_match = re.search(r'"en":\s*\{', content)
ru_start = ru_match.end()
en_start = en_match.end()

# Extract RU dict text
depth = 1
i = ru_start
while depth > 0 and i < en_match.start():
    if content[i] == '{': depth += 1
    elif content[i] == '}': depth -= 1
    i += 1
ru_text = content[ru_start:i-1]

# Extract EN dict text
depth = 1
i = en_start
while depth > 0:
    if content[i] == '{': depth += 1
    elif content[i] == '}': depth -= 1
    i += 1
en_text = content[en_start:i-1]

# Extract all keys
ru_keys = set(re.findall(r'"([^"]+)"\s*:', ru_text))
en_keys = set(re.findall(r'"([^"]+)"\s*:', en_text))

# Duplicates in RU
ru_key_list = re.findall(r'"([^"]+)"\s*:', ru_text)
dupes = [(k, v) for k, v in Counter(ru_key_list).items() if v > 1]
if dupes:
    print("Duplicate RU keys:", dupes)

# Find missing in EN
missing = sorted(ru_keys - en_keys)

print(f"RU keys: {len(ru_keys)}")
print(f"EN keys: {len(en_keys)}")
print(f"Missing in EN: {len(missing)}")
print()
for k in missing:
    # Find the RU value
    # Try simple string value first
    pattern = re.escape(k) + r'"\s*:\s*"([^"]*)"'
    m = re.search(pattern, ru_text)
    if m:
        val = m.group(1)[:80]
    else:
        # Multi-line string
        pattern = re.escape(k) + r'"\s*:\s*\('
        m = re.search(pattern, ru_text)
        if m:
            val = "(multi-line text)"
        else:
            val = "(complex value)"
    print(f'  "{k}": "{val}"')
