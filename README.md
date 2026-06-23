# Aso-z — AI-Powered Telegram Bot

[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://python.org)
[![aiogram](https://img.shields.io/badge/aiogram-3.x-blue)](https://docs.aiogram.dev)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Aso-z** is a feature-rich Telegram bot that connects users to **any OpenAI-compatible API**. It supports multi-provider chat, multimodal inputs (images, voice, video, documents), vibe-coding (AI writes code into workspaces), and group chat with mention detection — all through an intuitive inline keyboard interface.

Built with [aiogram 3.x](https://docs.aiogram.dev) and [SQLAlchemy 2.x](https://sqlalchemy.org).

---

## Features

### Core
- **Multi-provider support** — Connect any OpenAI-compatible API (OpenAI, Groq, OpenRouter, Ollama, LM Studio, and more)
- **Inline keyboard menus** — No commands needed after setup; everything is button-driven
- **Conversation history** — Adjustable context length per model
- **One-tap provider switching** — Switch active provider mid-conversation
- **Provider comparison** — Compare responses from multiple providers on the same query
- **Per-provider history clearing** — Clear only one provider's conversation history

### Multimodal
- **Image understanding (vision)** — Send photos and ask questions about them
- **Voice messages** — Transcribe with Whisper and reply via text or streaming
- **Video & GIFs** — Analyze video content
- **Document processing** — Read text documents, images, ZIP archives with code
- **Text-to-Speech** — Generate voice responses

### Vibe Coding
- **AI-assisted software development** — Describe what you want, AI writes the code
- **Isolated workspaces** — Each project gets its own directory
- **File management** — Browse, create, download, and upload files
- **PTY terminal** — Run commands in project workspaces (Unix only)
- **Zip export/import** — Download full projects or upload existing ones

### Group Chat
- **Mention detection** — Respond when the bot's name is mentioned (supports Russian name variations)
- **Reply-to-bot mode** — Reply to the bot's message to continue the thread
- **Public API sharing** — Users can opt-in to share their API key with the group

### Security
- **Encrypted API keys** — Provider API keys encrypted at rest using Fernet (PBKDF2)
- **Rate limiting** — Sliding-window rate limiter per user
- **Circuit breaker** — Automatic fallback on provider failures (3 failures in 60s → 30s cooldown)

---

## Quick Start

### Prerequisites
- Python 3.11+
- Telegram Bot Token (from [@BotFather](https://t.me/BotFather))

### Installation

```bash
# Clone the repository
git clone <your-repo-url>
cd Aso-z

# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scripts\activate   # Windows

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env — fill in BOT_TOKEN, OWNER_ID, and ENCRYPTION_SECRET_KEY

# Generate encryption key (if you didn't set ENCRYPTION_SECRET_KEY)
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())" > .crypto_key

# Run the bot
python bot.py
```

### Docker

```bash
docker compose up -d
```

For production with resource limits:
```bash
docker compose -f docker-compose.prod.yml up -d
```

---

## Configuration

All configuration is via `.env` file (see [`.env.example`](.env.example) for full documentation):

| Variable                   | Required | Default          | Description                                      |
|----------------------------|----------|------------------|--------------------------------------------------|
| `BOT_TOKEN`                | Yes      | —                | Telegram Bot token from @BotFather               |
| `OWNER_ID`                 | Yes      | `0`              | Telegram user ID of the bot owner                 |
| `ENCRYPTION_SECRET_KEY`    | Yes*     | —                | Fernet-compatible key (32 bytes in base64)        |
| `BOT_NAME`                 | No       | `Aso`            | Display name for the bot                          |
| `GROUP_TARGET_NAMES`       | No       | `aso,асо`        | Names the bot responds to in group chats          |
| `DATABASE_URL`             | No       | SQLite (local)   | Database connection string                        |
| `REDIS_URL`                | No       | —                | Redis URL for session storage (optional)          |
| `WORKSPACES_DIR`           | No       | `./workspaces`   | Directory for vibe-coding projects                |

> \* `ENCRYPTION_SECRET_KEY` can alternatively be stored in `.crypto_key` file (one line, base64-encoded).  
> Generate with: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())" > .crypto_key`

---

## Compatible Providers

| Provider    | Base URL                            | API Key Pattern |
|-------------|-------------------------------------|-----------------|
| OpenAI      | `https://api.openai.com`            | `sk-...`        |
| Groq        | `https://api.groq.com/openai`       | `gsk_...`       |
| OpenRouter  | `https://openrouter.ai/api`         | `sk-or-...`     |
| Ollama      | `http://localhost:11434/v1`         | `ollama`        |
| LM Studio   | `http://localhost:1234/v1`          | `lm-studio`     |
| Any OpenAI-compatible | Your custom endpoint      | Varies          |

---

## Project Structure

```
Aso-z/
├── bot.py                  # Entry point — initializes crypto, DB, workspaces, starts polling
├── config.py               # Configuration loader (.env → globals)
├── Dockerfile              # Docker image definition
├── docker-compose.yml      # Docker Compose (development)
├── docker-compose.prod.yml # Docker Compose (production with resource limits)
├── requirements.txt        # Python dependencies
├── .env.example            # Example environment configuration
├── .gitignore              # Git ignore rules
├── database/
│   ├── engine.py           # Async SQLAlchemy engine creation
│   ├── models.py           # ORM models (User, Provider, Message, GroupSetting, etc.)
│   └── session.py          # Async session factory
├── handlers/               # Message/command handlers
│   ├── common.py           # /start, /help, /reasoning, back/cancel buttons
│   ├── chat.py             # Main chat — streaming AI responses, /cancel
│   ├── group_chat.py       # Group chat logic — /public, /public_status
│   ├── multimodal.py       # Photos, voice, video, documents
│   ├── providers.py        # Provider CRUD (FSM wizards)
│   ├── vibe.py             # Vibe-coding workspace management
│   ├── orchestrator.py     # Multi-provider orchestration
│   └── ...
├── keyboards/
│   └── menus.py            # All inline and reply keyboard builders
├── middlewares/
│   └── db.py               # DB session injection middleware
├── services/
│   ├── ai_client.py        # HTTP client for OpenAI-compatible APIs (streaming + non-streaming)
│   ├── crypto.py           # Fernet-based encryption service
│   ├── circuit_breaker.py  # Provider failure detection and cooldown
│   ├── multimodal.py       # Vision, Whisper, document processing
│   ├── translations.py     # i18n — Russian and English
│   ├── system_provider.py  # Built-in "Aso Command" provider with quotas
│   ├── providers/          # Provider abstraction layer
│   │   ├── base.py         # Base provider interface
│   │   ├── registry.py     # Provider registry
│   │   └── openai_compat.py # OpenAI-compatible implementation
│   ├── vibe/               # Vibe-coding engine
│   │   ├── workspace.py    # File tree, create/delete
│   │   ├── files.py        # File operations
│   │   ├── archive.py      # Zip/unzip
│   │   └── terminal.py     # PTY subsystem (Unix only)
│   └── ...
├── states/                 # FSM state definitions
├── utils/
│   ├── validators.py       # Input validation (API keys, URLs, models, etc.)
│   ├── name_detector.py    # Russian name variant matching
│   └── rate_limiter.py     # Sliding-window rate limiter
├── scripts/
│   └── migrate_db.py       # Database migration helper
└── tests/
    ├── test_utils.py       # Validator tests
    ├── test_security.py    # Security tests
    ├── test_vibe.py        # Vibe-coding tests
    └── test_new_services.py # Provider service tests
```

---

## Architecture

### Request Flow

```
User Message → aiogram Dispatcher → Middleware (DB session injection)
  → Handler (matched by router order)
    → Provider API call (via services/ai_client or services/providers)
      → Response streamed back to Telegram
```

### Router Registration Order
Handlers are registered in this order (critical for correct message routing):
1. `common` — Commands and menus
2. `providers` — Provider management wizards
3. `vibe` — Vibe-coding interactions
4. `multimodal` — Photos, voice, video (excluded during vibe-coding mode)
5. `chat` — Catch-all text chat (last)
6. `group_chat` — Group-specific commands

### API Key Security
- Provider API keys are encrypted at rest using **Fernet** (symmetric encryption with PBKDF2-derived key)
- The `api_key_encrypted` column stores encrypted keys; `api_key` (legacy) stores plaintext
- Keys are encrypted via `set_api_key()` and decrypted on-the-fly via `get_api_key()`
- The `ENCRYPTION_SECRET_KEY` environment variable (or `.crypto_key` file) provides the master key

### Database
- Default: **SQLite** via `aiosqlite` (file `data/bot.db`)
- Optional: **PostgreSQL** via `asyncpg` (set `DATABASE_URL`)
- Async ORM: SQLAlchemy 2.x with `create_async_engine`
- Tables: `users`, `providers`, `models`, `messages`, `group_settings`, `bot_responses`, `projects`, `vibe_sessions`, `user_quotas`

---

## Development

### Running Tests

```bash
pytest tests/ -v
pytest tests/ --cov=utils --cov-report=html   # with coverage
```

### Code Style

```bash
black .
isort .
mypy .
```

---

## Security Considerations

Before deploying publicly:

1. **Remove or replace** all hardcoded Telegram IDs, bot tokens, and user-specific data (see [Sensitive Data Audit](#sensitive-data-audit))
2. **Generate a unique encryption key** — do not reuse keys from other deployments
3. **Use environment variables or Docker secrets** — never commit `.env` or `.crypto_key`
4. **Secure your database** — if using PostgreSQL, use strong passwords and restrict network access
5. **Review workspaces/** — this directory may contain user-uploaded code; treat it as untrusted
6. **Rate limiting** — the built-in rate limiter provides basic protection; consider adding reverse-proxy rate limiting for production

## Sensitive Data Audit

The following items should be replaced with placeholders before making the repository public:

| Location | Issue | Action |
|----------|-------|--------|
| `.env` | Contains live `BOT_TOKEN`, `OWNER_ID`, `ENCRYPTION_SECRET_KEY` | Already in `.gitignore`; use `.env.example` instead |
| `workspaces/1/Imposter_bot/Imposter_bot/.env` | Leaked Telegram bot token in sub-project | Delete or replace with placeholder |
| `test_bot.py` | Hardcoded `chat_id: 7311515527` (owner's Telegram ID) and path to Windows user's `.env` | Replace with `0` or a test ID |
| `services/translations.py` (lines 183, 698) | Hardcoded `@aiAsobot` bot username in help text | Replace with `{BOT_USERNAME}` or `@your_bot` |
| `README.md` | References old project name `z_telegram_bot` | Already updated in this README |
| `docker-compose.yml` & `docker-compose.prod.yml` | `GROUP_TARGET_NAMES` defaults to `jack,ken` — personal names | Changed to `aso,асо` in this README |

---

## License

This project is provided as-is. See [LICENSE](LICENSE) for details.

---

## Acknowledgements

- Built with [aiogram](https://docs.aiogram.dev) — asynchronous Telegram bot framework
- AI providers powered by [OpenAI-compatible APIs](https://platform.openai.com)
- Encryption via [cryptography](https://cryptography.io) (Fernet)
