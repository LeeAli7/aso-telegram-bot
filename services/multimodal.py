"""
Мультимодальный сервис:
- Скачивание и кодирование изображений (base64) для vision API
- Транскрипция голосовых через Whisper-совместимый endpoint
- Чтение текстовых файлов для контекста
- Поиск провайдера для модальности
"""

import asyncio
import base64
import io
import httpx
import logging
from pathlib import Path
from aiogram import Bot
from aiogram.types import PhotoSize, Voice, Document
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from services.translations import tr

logger = logging.getLogger(__name__)


# Расширения, которые читаются как текст
TEXT_EXTENSIONS = {
    '.py', '.js', '.ts', '.jsx', '.tsx', '.html', '.css',
    '.json', '.yaml', '.yml', '.toml', '.md', '.txt', '.sh',
    '.go', '.rs', '.java', '.c', '.cpp', '.h', '.sql',
    '.env', '.gitignore', '.dockerfile', '.xml', '.php',
    '.rb', '.swift', '.kt', '.cs', '.r', '.m',
}

IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.webp'}


async def download_as_base64(bot: Bot, file_id: str) -> tuple[bytes, str]:
    """Скачивает файл по file_id и возвращает (bytes, base64_string)."""
    file = await bot.get_file(file_id)
    buf = io.BytesIO()
    await bot.download_file(file.file_path, destination=buf)
    data = buf.getvalue()
    return data, base64.b64encode(data).decode('utf-8')


def get_image_media_type(file_path: str) -> str:
    ext = Path(file_path).suffix.lower()
    return {
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.png': 'image/png',
        '.gif': 'image/gif',
        '.webp': 'image/webp',
    }.get(ext, 'image/jpeg')


def build_vision_payload(
    messages_history: list[dict],
    user_text: str,
    image_b64: str,
    media_type: str,
) -> list[dict]:
    """
    Строит список messages для vision-запроса (OpenAI-совместимый формат).
    """
    msgs = list(messages_history)
    msgs.append({
        "role": "user",
        "content": [
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:{media_type};base64,{image_b64}"
                }
            },
            {
                "type": "text",
                "text": user_text or "Опиши это изображение."
            }
        ]
    })
    return msgs


async def transcribe_voice(
    bot: Bot,
    voice: Voice,
    provider_base_url: str,
    provider_api_key: str,
    model: str = "whisper-1",
    lang: str = "ru",
) -> str:
    """
    Скачивает голосовое сообщение и транскрибирует через Whisper API.
    Возвращает расшифровку или сообщение об ошибке.
    """
    # Скачиваем ogg
    raw_bytes, _ = await download_as_base64(bot, voice.file_id)

    url = f"{provider_base_url.rstrip('/')}/audio/transcriptions"
    headers = {"Authorization": f"Bearer {provider_api_key}"}

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                url,
                headers=headers,
                files={"file": ("voice.ogg", raw_bytes, "audio/ogg")},
                data={"model": model, "language": "ru"},
            )

        if response.status_code == 200:
            data = response.json()
            return data.get("text", "").strip()

        return tr(lang, "ai_error_whisper_status", status_code=response.status_code, msg=response.text[:200])

    except httpx.ConnectError:
        return tr(lang, "ai_error_whisper_connection", url=provider_base_url)
    except Exception as e:
        return tr(lang, "ai_error_transcription", error=e)


async def read_document_content(bot: Bot, document: Document) -> tuple[str, str]:
    """
    Скачивает документ и возвращает (тип, содержимое).
    тип: 'text' | 'image' | 'video' | 'zip' | 'unsupported'
    """
    file_name = document.file_name or "file"
    ext = Path(file_name).suffix.lower()
    mime = (document.mime_type or "").lower()

    # Текстовые файлы (по расширению ИЛИ mime-типу)
    is_text = ext in TEXT_EXTENSIONS or any(
        mime.startswith(t) for t in ('text/', 'application/json', 'application/xml', 'application/javascript')
    )

    if is_text:
        raw, _ = await download_as_base64(bot, document.file_id)
        try:
            text = raw.decode('utf-8', errors='replace')
            if len(text) > 12000:
                text = text[:12000] + "\n\n... (файл обрезан)"
            return 'text', text
        except Exception as e:
            return 'text', f"(ошибка чтения: {e})"

    # Изображения
    is_image = ext in IMAGE_EXTENSIONS or mime.startswith('image/')
    if is_image:
        _, b64 = await download_as_base64(bot, document.file_id)
        media_type = get_image_media_type(file_name)
        return 'image', f"{media_type}|{b64}"

    # Видео
    is_video = ext in {'.mp4', '.avi', '.mov', '.mkv', '.webm'} or mime.startswith('video/')
    if is_video:
        raw, _ = await download_as_base64(bot, document.file_id)
        if len(raw) <= 15 * 1024 * 1024:
            b64 = base64.b64encode(raw).decode('utf-8')
            return 'video', b64
        return 'unsupported', f"видео слишком большое ({len(raw) / 1024 / 1024:.1f} MB)"

    # GIF (может прийти как document)
    if ext == '.gif' or mime == 'image/gif':
        _, b64 = await download_as_base64(bot, document.file_id)
        return 'image', f"image/gif|{b64}"

    # Архивы
    if ext == '.zip' or mime in ('application/zip', 'application/x-zip-compressed'):
        raw, _ = await download_as_base64(bot, document.file_id)
        return 'zip', raw

    # Аудио
    if ext in {'.mp3', '.wav', '.ogg', '.flac', '.m4a'} or mime.startswith('audio/'):
        raw, _ = await download_as_base64(bot, document.file_id)
        return 'audio', raw

    return 'unsupported', file_name


async def send_vision_request(
    provider_base_url: str,
    provider_api_key: str,
    model: str,
    system_prompt: str,
    messages: list[dict],
    temperature: float = 0.7,
    lang: str = "ru",
) -> str:
    """Отправляет vision-запрос к OpenAI-совместимому API (без стриминга)."""
    from services.ai_client import _retry_request

    all_messages = []
    if system_prompt:
        all_messages.append({"role": "system", "content": system_prompt})
    all_messages.extend(messages)

    headers = {
        "Authorization": f"Bearer {provider_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": all_messages,
        "temperature": temperature,
        "stream": False,
    }
    url = f"{provider_base_url.rstrip('/')}/chat/completions"

    try:
        response = await _retry_request("POST", url, json=payload, headers=headers, timeout=180.0)

        if response.status_code == 200:
            return response.json()["choices"][0]["message"]["content"]

        try:
            error_msg = response.json().get("error", {}).get("message", response.text)
        except Exception:
            error_msg = response.text
        return tr(lang, "ai_error_status", status_code=response.status_code, error_msg=error_msg[:300])

    except httpx.TimeoutException:
        logger.error("Vision request timeout for %s", provider_base_url)
        return tr(lang, "ai_error_timeout")
    except httpx.ConnectError:
        logger.error("Vision connection failed to %s", provider_base_url)
        return tr(lang, "ai_error_connection", base_url=provider_base_url)
    except Exception as e:
        logger.exception("Vision request failed to %s", provider_base_url)
        return tr(lang, "ai_error_unexpected", error=e)


async def send_vision_request_stream(
    provider_base_url: str,
    provider_api_key: str,
    model: str,
    system_prompt: str,
    messages: list[dict],
    temperature: float = 0.7,
    lang: str = "ru",
):
    """
    Стриминг-версия vision-запроса.
    Генерирует кортежи (content_chunk, reasoning_chunk).
    """
    import json as _json
    from services.ai_client import MAX_RETRIES, RETRY_BACKOFF, _should_retry

    all_messages = []
    if system_prompt:
        all_messages.append({"role": "system", "content": system_prompt})
    all_messages.extend(messages)

    headers = {
        "Authorization": f"Bearer {provider_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": all_messages,
        "temperature": temperature,
        "stream": True,
    }
    url = f"{provider_base_url.rstrip('/')}/chat/completions"

    last_error = None
    for attempt in range(MAX_RETRIES):
        try:
            async with httpx.AsyncClient(timeout=180.0) as client:
                async with client.stream("POST", url, json=payload, headers=headers) as response:
                    if response.status_code != 200:
                        error_text = ""
                        async for chunk in response.aiter_text():
                            error_text += chunk
                        try:
                            error_data = _json.loads(error_text)
                            error_msg = error_data.get("error", {}).get("message", error_text)
                        except Exception:
                            error_msg = error_text[:300]
                        if _should_retry(response.status_code) and attempt < MAX_RETRIES - 1:
                            delay = RETRY_BACKOFF[attempt]
                            logger.warning(
                                "Vision stream attempt %d/%d returned %d, retrying in %ds",
                                attempt + 1, MAX_RETRIES, response.status_code, delay,
                            )
                            await asyncio.sleep(delay)
                            continue
                        yield (tr(lang, "ai_error_status", status_code=response.status_code, error_msg=error_msg), "")
                        return

                    async for line in response.aiter_lines():
                        if not line or not line.startswith("data: "):
                            continue
                        data_str = line[6:]
                        if data_str == "[DONE]":
                            return

                        try:
                            chunk_data = _json.loads(data_str)
                            delta = chunk_data["choices"][0].get("delta", {})
                            content = delta.get("content", "")
                            reasoning = delta.get("reasoning_content", "")
                            if content or reasoning:
                                yield (content, reasoning)
                        except (_json.JSONDecodeError, KeyError, IndexError):
                            continue
                    return  # success

        except (httpx.TimeoutException, httpx.ConnectError) as e:
            last_error = e
            if attempt < MAX_RETRIES - 1:
                delay = RETRY_BACKOFF[attempt]
                logger.warning(
                    "Vision stream connect attempt %d/%d failed, retrying in %ds",
                    attempt + 1, MAX_RETRIES, delay,
                )
                await asyncio.sleep(delay)
            else:
                logger.error("Vision stream connection failed after %d attempts", MAX_RETRIES)

    if last_error:
        if isinstance(last_error, httpx.TimeoutException):
            yield (tr(lang, "ai_error_timeout"), "")
        elif isinstance(last_error, httpx.ConnectError):
            yield (tr(lang, "ai_error_connection", base_url=provider_base_url), "")
        else:
            yield (tr(lang, "ai_error_unexpected", error=str(last_error)), "")


# ──────────────────────────────────────
# Поиск провайдера для модальности
# ──────────────────────────────────────

MODALITY_MAP = {
    "photo": "photo",
    "animation": "photo",
    "video": "video",
    "video_note": "video",
    "voice": "stt",
}


async def resolve_modality_provider(
    session: AsyncSession, user_id: int, telegram_type: str
) -> object | None:
    """
    Возвращает Model для заданного типа медиа, или None если не поддерживается.
    telegram_type: 'photo', 'voice', 'animation', 'video', 'video_note', 'document'

    Логика:
    1. Основной провайдер → его active_model поддерживает модальность? → используем его
    2. Нет → есть спец. модель (ModalityProvider)? → используем её
    3. Нет → возвращаем None
    """
    from database.models import User, Provider, Model, ModalityProvider

    modality = MODALITY_MAP.get(telegram_type, telegram_type)

    # 1. Пробуем active_model основного провайдера
    result = await session.execute(
        select(Provider).where(
            Provider.user_id == user_id,
            Provider.is_active == True,
        )
    )
    main_provider = result.scalar_one_or_none()

    if main_provider and main_provider.active_model:
        main_model = main_provider.active_model
        supports = {
            "photo": main_model.supports_vision,
            "video": main_model.supports_vision,
            "stt": main_model.supports_stt,
            "tts": main_model.supports_tts,
            "web_search": main_model.supports_web_search,
        }
        if supports.get(modality, False):
            return main_model

    # 2. Пробуем спец. модель (ModalityProvider)
    result = await session.execute(
        select(ModalityProvider).where(
            ModalityProvider.user_id == user_id,
            ModalityProvider.modality == modality,
        )
    )
    mp = result.scalar_one_or_none()

    if mp and mp.model:
        return mp.model

    # 3. Не поддерживается
    return None
