# AI Bot — персональный ИИ-пульт в Telegram

Telegram-бот, который подключается к любому OpenAI-совместимому API и управляется кнопочным меню.

## Возможности

- Подключение любых OpenAI-совместимых провайдеров (OpenAI, Groq, OpenRouter, Ollama и др.)
- Управление через Reply-клавиатуру — никаких команд
- Хранение контекста диалога (настраиваемая длина)
- Переключение между провайдерами в один тап
- Сравнение двух провайдеров — параллельные ответы на один запрос
- Очистка истории по провайдеру
- Все запросы к ИИ идут с твоих ключей — никаких посредников

## Установка

```bash
git clone <repo>
cd z_telegram_bot

# Установить зависимости
pip install -r requirements.txt

# Скопировать .env
cp .env.example .env
# Вписать BOT_TOKEN в .env

# Запустить
python bot.py
```

## Структура проекта

```
z_telegram_bot/
├── bot.py              # точка входа
├── config.py           # конфиг
├── .env                # токен бота (создать самому)
├── .env.example        # пример .env
├── requirements.txt
├── database/
│   ├── engine.py       # подключение к БД
│   ├── models.py       # таблицы (User, Provider, Message, ...)
│   └── session.py      # сессия БД
├── handlers/
│   ├── common.py       # /start, главное меню, назад
│   ├── providers.py    # управление провайдерами (FSM)
│   ├── chat.py         # чат + режим сравнения
│   ├── group_chat.py   # групповые чаты
│   ├── multimodal.py   # фото/голос/видео/документы
│   └── vibe.py         # виб-кодинг
├── keyboards/
│   └── menus.py        # все клавиатуры
├── middlewares/
│   └── db.py           # инжекция сессии БД
├── services/
│   ├── ai_client.py    # HTTP-запросы к API
│   ├── crypto.py       # шифрование ключей
│   ├── circuit_breaker.py
│   ├── multimodal.py   # vision/whisper/документы
│   └── vibe.py         # workspace/PTY
├── states/
│   ├── provider.py     # FSM состояния
│   └── vibe.py         # FSM для виб-кодинга
├── utils/
│   ├── validators.py
│   ├── name_detector.py
│   └── rate_limiter.py
├── scripts/
│   └── migrate_db.py
└── tests/
    └── test_utils.py
```

## Совместимые провайдеры

| Провайдер   | Base URL                        | API Key         |
|-------------|----------------------------------|-----------------|
| OpenAI      | https://api.openai.com           | sk-...          |
| Groq        | https://api.groq.com/openai      | gsk_...         |
| OpenRouter  | https://openrouter.ai/api        | sk-or-...       |
| Ollama      | http://localhost:11434/v1        | ollama          |
| LM Studio   | http://localhost:1234/v1         | lm-studio       |
