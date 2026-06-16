import re, os

skip_dirs = {".venv", "__pycache__", "workspaces", ".git", "node_modules"}
root = "."

files_to_check = []
for dirpath, dirnames, filenames in os.walk(root):
    dirnames[:] = [d for d in dirnames if d not in skip_dirs]
    for fn in filenames:
        if fn.endswith('.py') and fn != 'translations.py':
            files_to_check.append(os.path.join(dirpath, fn))

# User-facing patterns (not docstrings, not logs, not filter patterns, not comments)
for fp in sorted(files_to_check):
    with open(fp, 'r', encoding='utf-8') as f:
        try:
            lines = f.readlines()
        except:
            continue

    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        
        # Skip docstrings
        if stripped.startswith('"""'):
            continue
        # Skip comments
        if stripped.startswith('#'):
            continue
        # Skip empty
        if not stripped:
            continue
        
        has_cyrillic = bool(re.search(r'[А-Яа-яЁё]', stripped))
        if not has_cyrillic:
            continue
        
        # We want STRING literals with Russian text, but not:
        # - Docstrings ("""...""")
        # - tr() calls
        # - TRANSLATIONS dict
        # - log messages
        if 'tr(' in stripped or 'TRANSLATIONS' in stripped:
            continue
        if 'logger.' in stripped or 'log.' in stripped:
            continue
        if 'F.text' in stripped:  # Filter patterns - already dual
            continue
        
        # Now check: does it look like a user-facing string?
        # User-facing strings typically have ⚠️, error messages, or are assigned to a variable
        # or passed to message.answer(), message.edit_text(), etc.
        
        # Check for common patterns
        is_user_facing = False
        triggers = ['message.answer', 'message.edit_text', 'callback.message.answer',
                    'callback.message.edit_text', 'return "', 'return f"', 
                    'reply_markup=', 'text="', "text='",
                    'caption or', 'prompt =', 'user_text =',
                    'raise SecurityError', 'raise ValueError',
                    '="Новый чат', "='Новый чат",
                    'name="Новый чат', "name='Новый чат",
                    'f"⚠️']
        
        for t in triggers:
            if t in stripped:
                is_user_facing = True
                break
        
        # Check for security exceptions
        if 'SecurityError(' in stripped or 'return "' in stripped and '⚠️' in stripped:
            is_user_facing = True
        
        if is_user_facing and len(stripped) < 300:
            print(f"{fp}:L{i}: {stripped[:150]}")
