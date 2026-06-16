"""
Launcher — запускает bot.py через uv python напрямую, минуя Scripts/python.exe.
Блокировка через CreateFileW (атомарно на NTFS) — дубликат вылетает.
"""
import os, sys, ctypes, atexit

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
LOCK_FILE = os.path.join(PROJECT_DIR, ".bot.lock")
VENV_SP = os.path.join(PROJECT_DIR, ".venv", "Lib", "site-packages")

# Путь к настоящему uv python (не Scripts/python.exe)
UV_PYTHON = r"C:\Users\muham\AppData\Roaming\uv\python\cpython-3.11-windows-x86_64-none\python.exe"

# Добавляем site-packages венва
if os.path.isdir(VENV_SP) and VENV_SP not in sys.path:
    sys.path.insert(0, VENV_SP)

# Атомарная блокировка
_LOCK_FD = None

try:
    _LOCK_FD = ctypes.windll.kernel32.CreateFileW(
        LOCK_FILE,
        0x80000000 | 0x40000000,  # GENERIC_READ | GENERIC_WRITE
        0,                         # no sharing — атомарно
        None,
        2,                         # CREATE_ALWAYS
        0x80,                      # FILE_ATTRIBUTE_NORMAL
        None,
    )
    if not _LOCK_FD or _LOCK_FD == -1:
        _LOCK_FD = None
        print("Launcher: another instance is running (lock held), exiting", flush=True)
        sys.exit(0)
    print(f"Launcher: lock acquired (PID {os.getpid()})", flush=True)
except Exception as e:
    print(f"Launcher: lock error — {e}, proceeding anyway", flush=True)

def _unlock():
    global _LOCK_FD
    if _LOCK_FD:
        ctypes.windll.kernel32.CloseHandle(_LOCK_FD)
        _LOCK_FD = None
    try:
        if os.path.exists(LOCK_FILE):
            os.remove(LOCK_FILE)
    except OSError:
        pass

atexit.register(_unlock)

os.chdir(PROJECT_DIR)
sys.argv[0] = os.path.join(PROJECT_DIR, "bot.py")

import bot
import asyncio

try:
    asyncio.run(bot.main())
finally:
    _unlock()
