from dotenv import load_dotenv
import os

current_dir = os.path.dirname(os.path.abspath(__file__))
env_path = os.path.join(current_dir, '.env')
load_dotenv(env_path)

BOT_TOKEN = os.getenv("BOT_TOKEN")
try:
    OWNER_ID = int(os.getenv("OWNER_ID", "0"))
except (ValueError, TypeError):
    OWNER_ID = 0

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не задан в .env файле")

# ── Database ──
# База данных за пределами OneDrive — иначе SQLite тормозит из-за синхронизации
_LOCALAPPDATA = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
DATABASE_DIR = os.path.join(_LOCALAPPDATA, "z-isxod-bot")
DATABASE_PATH = os.path.join(DATABASE_DIR, "bot.db")
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite+aiosqlite:///{DATABASE_PATH}")
DATABASE_DRIVER = "postgresql" if "postgresql" in DATABASE_URL else "sqlite"

# Старый путь (на OneDrive) — для авто-миграции
OLD_DATABASE_PATH = os.path.join(current_dir, "bot.db")

# ── Redis (optional) ──
REDIS_URL = os.getenv("REDIS_URL", "")
REDIS_ENABLED = bool(REDIS_URL)

# ── Encryption ──
_ENCRYPTION_KEY: str | None = None


def get_encryption_key() -> str:
    global _ENCRYPTION_KEY
    if _ENCRYPTION_KEY is not None:
        return _ENCRYPTION_KEY

    key = os.getenv("ENCRYPTION_SECRET_KEY")
    if key:
        _ENCRYPTION_KEY = key
        return key

    key_file = os.path.join(current_dir, ".crypto_key")
    if os.path.exists(key_file):
        with open(key_file) as f:
            _ENCRYPTION_KEY = f.read().strip()
        return _ENCRYPTION_KEY

    raise RuntimeError(
        "ENCRYPTION_SECRET_KEY не задан. Установи переменную окружения ENCRYPTION_SECRET_KEY "
        "или создай файл .crypto_key со строкой ключа (Fernet-совместимый, 32 байта в base64).\n"
        "Пример генерации:\n"
        "  python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\" > .crypto_key"
    )


BOT_NAME = os.getenv("BOT_NAME", "Aso")

GROUP_TARGET_NAMES = [n.strip() for n in os.getenv("GROUP_TARGET_NAMES", "aso,асо").split(",") if n.strip()]

WORKSPACES_DIR = os.getenv("WORKSPACES_DIR", os.path.join(current_dir, "workspaces"))


def ensure_workspaces_dir() -> None:
    os.makedirs(WORKSPACES_DIR, exist_ok=True)
