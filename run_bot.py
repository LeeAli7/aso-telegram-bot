#!/usr/bin/env python3
"""
Wrapper: запускает bot.py напрямую через uv-питон, без .venv/Scripts/python.exe.
Это исключает появление двух процессов (лаунчер + uv-питон).
"""
import os, sys, subprocess, site

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
VENV_SITE = os.path.join(PROJECT_DIR, ".venv", "Lib", "site-packages")

# uv-питон
UV_PYTHON = r"C:\Users\muham\AppData\Roaming\uv\python\cpython-3.11-windows-x86_64-none\python.exe"

if __name__ == "__main__":
    env = os.environ.copy()
    # Добавляем site-packages в PYTHONPATH
    pythonpath = env.get("PYTHONPATH", "")
    if VENV_SITE not in pythonpath:
        env["PYTHONPATH"] = VENV_SITE + os.pathsep + pythonpath if pythonpath else VENV_SITE

    os.chdir(PROJECT_DIR)
    sys.exit(subprocess.call([UV_PYTHON, "-u", "bot.py"], env=env))
