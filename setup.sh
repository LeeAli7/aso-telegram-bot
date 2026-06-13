#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "╔══════════════════════════════════════════╗"
echo "║      Z-Isxod Bot — автоматическая       ║"
echo "║           установка и запуск             ║"
echo "╚══════════════════════════════════════════╝"
echo ""

# ── Проверка Python ──
PYTHON=""
for cmd in python3 python; do
    if command -v "$cmd" &>/dev/null; then
        PYTHON="$cmd"
        break
    fi
done

if [ -z "$PYTHON" ]; then
    echo "[ERROR] Python не найден. Установи Python 3.11+"
    exit 1
fi

PY_VER=$($PYTHON --version 2>&1 | grep -oP '\d+\.\d+')
PY_MAJOR=$(echo "$PY_VER" | cut -d. -f1)
PY_MINOR=$(echo "$PY_VER" | cut -d. -f2)

if [ "$PY_MAJOR" -lt 3 ] || { [ "$PY_MAJOR" -eq 3 ] && [ "$PY_MINOR" -lt 11 ]; }; then
    echo "[ERROR] Нужен Python >= 3.11. Найдена версия:"
    $PYTHON --version
    exit 1
fi
echo "[OK] Python: $($PYTHON --version)"

# ── Виртуальное окружение ──
if [ -f ".venv/bin/python" ]; then
    echo "[OK] Виртуальное окружение уже существует"
    PYTHON=".venv/bin/python"
else
    echo "[..] Создаю виртуальное окружение..."
    $PYTHON -m venv .venv
    echo "[OK] Виртуальное окружение создано"
    PYTHON=".venv/bin/python"
fi

# ── Установка зависимостей ──
echo "[..] Устанавливаю зависимости..."
$PYTHON -m pip install --upgrade pip -q
$PYTHON -m pip install -r requirements.txt -q
echo "[OK] Зависимости установлены"

# ── Проверка .env ──
if [ -f ".env" ]; then
    echo "[OK] .env найден"
    # shellcheck source=/dev/null
    source .env 2>/dev/null || true
    if [ -z "$BOT_TOKEN" ] || [ "$BOT_TOKEN" = "your_bot_token_here" ]; then
        echo "[WARN] BOT_TOKEN не задан или не изменён."
        ask_token=true
    fi
else
    echo "[WARN] .env не найден. Создаю..."
    ask_token=true
fi

if [ "${ask_token}" = "true" ]; then
    read -r -p "Введи токен бота (от @BotFather): " BOT_TOKEN
    if [ -z "$BOT_TOKEN" ]; then
        echo "Токен обязателен. Запусти setup.sh снова."
        exit 1
    fi
    cat > .env << EOF
# Bot configuration
BOT_TOKEN=${BOT_TOKEN}

# Твой Telegram ID (для доступа к /stat)
OWNER_ID=0

# Ключ шифрования для API-ключей (оставь пустым — сгенерируется сам)
ENCRYPTION_SECRET_KEY=

# Имена для упоминаний в групповых чатах
GROUP_TARGET_NAMES=jack,ken
EOF
    echo "[OK] .env создан"
fi

# ── Директория workspaces ──
if [ ! -d "workspaces" ]; then
    mkdir -p workspaces
    echo "[OK] Папка workspaces/ создана"
else
    echo "[OK] Папка workspaces/ уже существует"
fi

# ── Тесты ──
echo ""
echo "─── Запуск тестов ──────────────────────────"
$PYTHON -m pytest tests/ -v || echo "[WARN] Некоторые тесты не прошли. Проверь вывод выше."

# ── Запуск ──
echo ""
echo "────────────────────────────────────────────"
echo "Установка завершена!"
echo ""
read -r -p "Запустить бота сейчас? (Y/n): " choice
case "$choice" in
    n|N) echo ""; echo "Для запуска: $PYTHON bot.py" ;;
    *)   echo ""; $PYTHON bot.py ;;
esac
