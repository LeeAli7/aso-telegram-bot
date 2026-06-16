import re
import os

# Files to scan (exclude translations.py itself and .venv)
root = "."
skip_dirs = {".venv", "__pycache__", "workspaces", ".git", "node_modules"}

russian_pattern = re.compile(r'[А-Яа-яЁё]')

files_to_check = []
for dirpath, dirnames, filenames in os.walk(root):
    dirnames[:] = [d for d in dirnames if d not in skip_dirs]
    for fn in filenames:
        if fn.endswith('.py') and fn != 'translations.py':
            files_to_check.append(os.path.join(dirpath, fn))

total = 0
for fp in sorted(files_to_check):
    with open(fp, 'r', encoding='utf-8') as f:
        try:
            lines = f.readlines()
        except:
            continue
    
    russian_lines = []
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        # Skip comments and empty lines
        if stripped.startswith('#'):
            continue
        # Look for string literals with Russian text
        if '"' in stripped or "'" in stripped:
            # Check if line has Russian text in quotes
            if russian_pattern.search(stripped):
                # Skip tr() calls and TRANSLATIONS dict
                if 'tr(' in stripped or 'TRANSLATIONS' in stripped:
                    continue
                # Skip type: ignore, pylint, etc.
                if 'type:' in stripped or 'noqa' in stripped:
                    continue
                # Skip encoding declarations
                if 'coding:' in stripped:
                    continue
                russian_lines.append((i, stripped[:120]))

    if russian_lines:
        print(f"\n=== {fp} ({len(russian_lines)} hits) ===")
        for ln, text in russian_lines:
            print(f"  L{ln}: {text}")
            total += 1

print(f"\n\nTotal hardcoded Russian strings: {total}")
