# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project overview

AI-powered Telegram bot (aiogram 3.x) that connects users to OpenAI-compatible APIs. Supports vibe-coding (AI writes code into isolated workspaces), multimodal input (photos/voice/video/documents), and group chat with mention detection. SQLite via SQLAlchemy async.

## Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Run bot
python bot.py

# Run tests
pytest tests/ -v

# Run tests with coverage
pytest tests/ --cov=utils --cov-report=html
```

## Architecture

### Entry point (`bot.py`)
Initializes crypto, workspaces dir, and DB explicitly (no side effects on import). Starts bot polling via `dp.start_polling()`. Router ordering controls which handler captures a message first: `common`, `providers`, `vibe`, `multimodal`, `chat` (last, catch-all text), `group_chat`.

### Database layer
- **`database/engine.py`** — `create_async_engine` with `pool_pre_ping=True`. `init_db()` calls `Base.metadata.create_all`.
- **`database/models.py`** — All ORM models: `User` (has `show_reasoning` bool field), `Provider` (encrypted API keys via `set_api_key`/`get_api_key`), `Message` (with `chat_type`/`chat_id` for dm/group), `GroupSetting`, `BotResponse`, `Project`, `VibeSession`.
- **`database/session.py`** — Re-exports `AsyncSessionFactory` as `async_session`.

### Middleware
- **`middlewares/db.py`** — `DbSessionMiddleware` creates an async session per update, injects it as `data["session"]`.

### Handlers
- **`handlers/common.py`** — `/start`, `/help`, `/reasoning` (toggles `User.show_reasoning` in DB), back/cancel buttons. Provides `get_or_create_user()` used everywhere.
- **`handlers/providers.py`** — Full CRUD for AI providers via FSM wizards. Inline keyboards for list/switch/delete/clear-history. First provider auto-activated; deleting active auto-switches to next.
- **`handlers/chat.py`** — Main chat and catch-all text handler. Streams AI responses with live updates via `stream_and_display()` (edits status msg in-place). Key helpers: `stream_and_send()` (stream → edit status → send remaining chunks), `send_non_streaming_reply()` (for non-streaming responses — edits status msg instead of delete+resend), `async_send_chunks()` (sends long text as multiple messages with delays), `markdown_to_html()` (Markdown→HTML with placeholders for code blocks). Handles `/cancel` command (sets flag checked during streaming). Group logic: `should_respond_in_group()` checks reply-to-bot (BotResponse lookup → public mode → sender's API → any public user) then mention detection.
- **`handlers/group_chat.py`** — `/public` (toggle per-user public mode), `/public_status` (list who shares API in group). Uses `Command()` filter, not `F.text`.
- **`handlers/multimodal.py`** — Photos/voice/GIFs/video/video-notes/documents. Non-streaming handlers use `send_non_streaming_reply()` from chat.py (edits status message). Voice/text-document handlers use `stream_and_send()` for streaming. Has vibe-mode variants that feed vision/voice into coding context.
- **`handlers/vibe.py`** — Vibe-coding: create/manage projects, AI writes files, PTY terminal, zip download/upload. When opening project with existing history, shows "Continue / Start Fresh" dialog. After AI creates files, shows inline download buttons for quick access.

### Services
- **`services/ai_client.py`** — `AIProvider` dataclass with `generate_response()` and `generate_response_stream()` (SSE). Retry with exponential backoff (3 attempts, 1s/2s/4s) on 5xx, 429, timeouts. Convenience functions: `send_message()`, `send_message_stream()`.
- **`services/circuit_breaker.py`** — `CircuitBreaker` class: 3 failures in 60s → 30s cooldown. Keyed by provider ID, in-memory.
- **`services/crypto.py`** — `CryptoService` using Fernet (PBKDF2). Singleton via `init_crypto()` / `crypto_service()`. Logs when initialized without key.
- **`services/multimodal.py`** — Vision request builders, Whisper transcription, document reader (classifies: text/image/video/zip/audio).
- **`services/vibe.py`** — Workspace management (file tree, create/delete, zip/unzip). PTY subsystem: `start_pty`/`kill_pty`/`write_pty`/`stream_pty` with heartbeat (120s "still running", 300s timeout warning), retry on TelegramRetryAfter, output shows beginning not tail. **PTY is Unix-only** — imports guarded by `PTY_AVAILABLE` flag; functions raise `RuntimeError` or return early on Windows.

### Keyboards (`keyboards/menus.py`)
All Reply/Inline keyboard builders. File listing uses ID-based callback data dedup (not raw filenames). File icons by extension.

### States
- **`states/provider.py`** — `AddProviderFSM` (7 states), `EditProviderFSM` (7 per-field states).
- **`states/vibe.py`** — `CreateProjectFSM`, `VibeMode`, `RunProject`, `TerminalMode`, `InteractiveSession`.

### Utilities
- **`utils/rate_limiter.py`** — Sliding-window rate limiter. Properties: `limit`, `remaining(key)`, `retry_after(key)`.
- **`utils/name_detector.py`** — `GroupMentionDetector` matches Russian name variations with word-boundary regex.
- **`utils/validators.py`** — `InputValidator` (API key/URL/model/temperature/context) and `MessageValidator`.

## Configuration (`config.py`)

Loads `.env` via python-dotenv at import time (only side effect). Other initialization is deferred:
- `get_encryption_key()` — lazy: reads env → `.crypto_key` file → generates+persists. Called explicitly in `bot.py:main()`, not at import.
- `ensure_workspaces_dir()` — creates `workspaces/`. Called explicitly in `bot.py:main()`.
- Key variables: `BOT_TOKEN` (required), `DATABASE_URL`, `WORKSPACES_DIR`.

## Key patterns

- **FSM states block text catch-all**: Handlers for free-form text check `await state.get_state()` and skip if FSM active, so multi-step forms aren't intercepted.
- **Router registration order**: `common` → `providers` → `vibe` → `multimodal` → `chat` → `group_chat`. `chat` is last as text catch-all. `multimodal` uses `~StateFilter(VibeMode.coding)` so vibe mode gets its own photo/voice handlers.
- **API key encryption**: Provider keys stored encrypted (Fernet) in `api_key_encrypted` column. `api_key` column is legacy unencrypted storage. `set_api_key()` encrypts and nulls `api_key`; `get_api_key()` decrypts or falls back.
- **Group chat API routing**: Reply to bot message → `BotResponse` table maps `(chat_id, message_id)` → `user_id` for API ownership. Falls back: sender's API → any public-mode user.
- **Database sessions**: Never stored on handler instances. Each update gets fresh session from `DbSessionMiddleware` injected as `data["session"]`. API routes use `async_session()` context manager.
- **Status message pattern**: For non-streaming replies, edit the status message in-place rather than delete+resend (avoids flicker). `send_non_streaming_reply()` in `chat.py` encapsulates this.
- **Callback data safety**: File names in callbacks use ID-based registry (`vfb:{id}`, `vdl:{id}`) to avoid `:` collisions and 64-byte limit.
- **`bot_username` injection**: aiogram injects `bot_username` via `dp.workflow_data["bot_username"]`. Handler signature: `bot_username: str | None = None`. Falls back to `None` if not configured (mention detection disabled).
- **Streaming cancellation**: Module-level `_cancel_flags: dict[int, bool]` in `handlers/chat.py`. `/cancel` sets the flag; streaming loop checks and breaks.
- **Multimodal error convention**: All error returns from `services/multimodal.py` start with `⚠️`. Callers check `raw_reply.startswith("⚠️")` before saving to vibe history.
- **Vibe session history**: Stored as single JSON string in `VibeSession.history_json`. Every append/truncation rewrites the full string — avoid adding history entries in tight loops. Large sessions will degrade; consider a child `VibeMessage` table if scaling.
- **PTY session key**: All PTY functions (`start_pty`, `kill_pty`, `get_pty_session`) key sessions by **Telegram user ID** (`message.from_user.id`), NOT database PK (`user.id`). Using the wrong ID makes processes unstoppable through the UI.
- **`_get_api_key(provider)`**: Extracts decrypted API key from a Provider ORM object. Defined locally in both `handlers/multimodal.py` and `handlers/vibe.py` (not centralized).
