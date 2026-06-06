"""
Мультимодальный хендлер:
- Фото → vision запрос к AI
- Голосовые → транскрипция Whisper → обычный чат
- Документы → чтение текста/изображения → контекст для AI
Работает в обычном чате (не вайб-режиме).
"""

import io
import base64
import asyncio
import httpx
import logging
from aiogram import Router, F
from aiogram.filters import StateFilter
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from aiogram.exceptions import TelegramBadRequest
from sqlalchemy.ext.asyncio import AsyncSession

from handlers.common import get_or_create_user, is_reasoning_enabled
from handlers.chat import (
    get_active_provider, get_history, save_messages,
    markdown_to_html, split_text, stream_and_send, async_send_chunks,
    send_non_streaming_reply,
)
from services.multimodal import (
    download_as_base64, get_image_media_type,
    build_vision_payload, transcribe_voice,
    read_document_content, send_vision_request,
)
from services.ai_client import send_message, send_message_stream
from states.vibe import VibeMode
from keyboards.menus import vibe_menu

router = Router()
logger = logging.getLogger(__name__)


def _get_api_key(provider) -> str:
    """Безопасно достаёт API ключ из провайдера."""
    if hasattr(provider, 'get_api_key'):
        return provider.get_api_key()
    return provider.api_key


async def _download_media(bot, file_id) -> tuple[bytes, str | None]:
    """Скачивает медиа-файл. Возвращает (bytes, error_message)."""
    try:
        tg_file = await bot.get_file(file_id)
        buf = io.BytesIO()
        await bot.download_file(tg_file.file_path, destination=buf)
        return buf.getvalue(), None
    except TelegramBadRequest:
        return b'', "Файл недоступен (возможно, удалён или истёк)."
    except Exception as e:
        logger.exception("Media download failed")
        return b'', f"Ошибка при скачивании файла: {e}"


# ──────────────────────────────────────
# Фото
# ──────────────────────────────────────

@router.message(F.photo, ~StateFilter(VibeMode.coding))
async def handle_photo(message: Message, session: AsyncSession, state: FSMContext):
    current_state = await state.get_state()
    if current_state is not None and current_state != VibeMode.coding:
        return  # Идёт FSM — не мешаем

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    provider = await get_active_provider(session, user.id)

    if not provider:
        await message.answer("У тебя нет активного провайдера. Добавь его в ⚙️ Провайдеры.")
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    if not message.photo:
        await message.answer("⚠️ Не удалось получить фото.")
        return
    photo = message.photo[-1]
    img_bytes, error = await _download_media(message.bot, photo.file_id)
    if error:
        await message.answer(f"⚠️ {error}")
        return

    b64 = base64.b64encode(img_bytes).decode('utf-8')
    caption = message.caption or "Опиши это изображение."

    history = await get_history(session, user.id, provider.id, provider.context_length)
    history_dicts = [{"role": m.role, "content": m.content} for m in history]

    vision_messages = build_vision_payload(history_dicts, caption, b64, "image/jpeg")

    status_msg = await message.answer("🖼️ <i>Анализирую изображение...</i>", parse_mode="HTML")

    api_key = _get_api_key(provider)
    reply = await send_vision_request(
        provider_base_url=provider.base_url,
        provider_api_key=api_key,
        model=provider.model,
        system_prompt=provider.system_prompt or "",
        messages=vision_messages,
        temperature=provider.temperature,
    )

    if not reply.startswith("⚠️"):
        await save_messages(session, user.id, provider.id, f"[Фото] {caption}", reply)

    await send_non_streaming_reply(status_msg, reply)


# ──────────────────────────────────────
# Голосовые сообщения
# ──────────────────────────────────────

@router.message(F.voice, ~StateFilter(VibeMode.coding))
async def handle_voice(message: Message, session: AsyncSession, state: FSMContext):
    current_state = await state.get_state()
    if current_state is not None and current_state != VibeMode.coding:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    provider = await get_active_provider(session, user.id)

    if not provider:
        await message.answer("У тебя нет активного провайдера. Добавь его в ⚙️ Провайдеры.")
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    api_key = _get_api_key(provider)

    transcript = await transcribe_voice(
        bot=message.bot,
        voice=message.voice,
        provider_base_url=provider.base_url,
        provider_api_key=api_key,
    )

    if transcript.startswith("⚠️"):
        await message.answer(
            f"{transcript}\n\n"
            "ℹ️ Whisper недоступен у этого провайдера. "
            "Попробуй написать текстом или подключи провайдер с поддержкой Whisper."
        )
        return

    await message.answer(
        f"🎤 <i>Расшифровка:</i> {transcript}",
        parse_mode="HTML"
    )
    await asyncio.sleep(0.3)
    await message.bot.send_chat_action(message.chat.id, "typing")

    history = await get_history(session, user.id, provider.id, provider.context_length)
    stream_gen = send_message_stream(provider, history, transcript)
    reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user))

    if not reply.startswith("⚠️"):
        await save_messages(session, user.id, provider.id, f"[Голосовое] {transcript}", reply)


# ──────────────────────────────────────
# GIF / анимации
# ──────────────────────────────────────

@router.message(F.animation, ~StateFilter(VibeMode.coding))
async def handle_animation(message: Message, session: AsyncSession, state: FSMContext):
    current_state = await state.get_state()
    if current_state is not None and current_state != VibeMode.coding:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    provider = await get_active_provider(session, user.id)

    if not provider:
        await message.answer("У тебя нет активного провайдера. Добавь его в ⚙️ Провайдеры.")
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    anim = message.animation
    img_bytes, error = await _download_media(message.bot, anim.file_id)
    if error:
        await message.answer(f"⚠️ {error}")
        return

    b64 = base64.b64encode(img_bytes).decode('utf-8')
    media_type = anim.mime_type or "video/mp4"
    caption = message.caption or "Опиши эту анимацию. Что на ней происходит?"

    status_msg = await message.answer("🖼️ <i>Анализирую анимацию...</i>", parse_mode="HTML")

    api_key = _get_api_key(provider)
    vision_messages = [{
        "role": "user",
        "content": [
            {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{b64}"}},
            {"type": "text", "text": caption},
        ]
    }]

    reply = await send_vision_request(
        provider_base_url=provider.base_url,
        provider_api_key=api_key,
        model=provider.model,
        system_prompt=provider.system_prompt or "",
        messages=vision_messages,
        temperature=provider.temperature,
    )

    if not reply.startswith("⚠️"):
        await save_messages(session, user.id, provider.id, f"[GIF] {caption}", reply)

    await send_non_streaming_reply(status_msg, reply)


# ──────────────────────────────────────
# Видео
# ──────────────────────────────────────

@router.message(F.video, ~StateFilter(VibeMode.coding))
async def handle_video(message: Message, session: AsyncSession, state: FSMContext):
    current_state = await state.get_state()
    if current_state is not None and current_state != VibeMode.coding:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    provider = await get_active_provider(session, user.id)

    if not provider:
        await message.answer("У тебя нет активного провайдера. Добавь его в ⚙️ Провайдеры.")
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    video = message.video
    caption = message.caption or ""

    video_bytes, error = await _download_media(message.bot, video.file_id)
    if error:
        await message.answer(f"⚠️ {error}")
        return

    if len(video_bytes) <= 15 * 1024 * 1024:
        b64 = base64.b64encode(video_bytes).decode('utf-8')
        media_type = video.mime_type or "video/mp4"
        prompt = caption or "Опиши это видео. Что на нём происходит, какие ключевые моменты?"

        status_msg = await message.answer("🎬 <i>Анализирую видео...</i>", parse_mode="HTML")

        api_key = _get_api_key(provider)
        vision_messages = [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{b64}"}},
                {"type": "text", "text": prompt},
            ]
        }]

        reply = await send_vision_request(
            provider_base_url=provider.base_url,
            provider_api_key=api_key,
            model=provider.model,
            system_prompt=provider.system_prompt or "",
            messages=vision_messages,
            temperature=provider.temperature,
        )

        if not reply.startswith("⚠️"):
            await save_messages(session, user.id, provider.id, f"[Видео] {caption}", reply)
    else:
        await message.answer(
            "🎬 Видео слишком большое для прямой отправки.\n"
            "Пришли, пожалуйста, скриншот или опиши текстом, что хочешь узнать."
        )
        return

    await send_non_streaming_reply(status_msg, reply)


# ──────────────────────────────────────
# Видеосообщения (кружки)
# ──────────────────────────────────────

@router.message(F.video_note, ~StateFilter(VibeMode.coding))
async def handle_video_note(message: Message, session: AsyncSession, state: FSMContext):
    current_state = await state.get_state()
    if current_state is not None and current_state != VibeMode.coding:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    provider = await get_active_provider(session, user.id)

    if not provider:
        await message.answer("У тебя нет активного провайдера. Добавь его в ⚙️ Провайдеры.")
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    video_note = message.video_note
    img_bytes, error = await _download_media(message.bot, video_note.file_id)
    if error:
        await message.answer(f"⚠️ {error}")
        return

    b64 = base64.b64encode(img_bytes).decode('utf-8')

    status_msg = await message.answer("🎬 <i>Анализирую видеосообщение...</i>", parse_mode="HTML")

    api_key = _get_api_key(provider)
    vision_messages = [{
        "role": "user",
        "content": [
            {"type": "image_url", "image_url": {"url": f"data:video/mp4;base64,{b64}"}},
            {"type": "text", "text": "Опиши это видеосообщение. Что на нём происходит?"},
        ]
    }]

    reply = await send_vision_request(
        provider_base_url=provider.base_url,
        provider_api_key=api_key,
        model=provider.model,
        system_prompt=provider.system_prompt or "",
        messages=vision_messages,
        temperature=provider.temperature,
    )

    if not reply.startswith("⚠️"):
        await save_messages(session, user.id, provider.id, "[Видеосообщение]", reply)

    await send_non_streaming_reply(status_msg, reply)


# ──────────────────────────────────────
# Документы / файлы
# ──────────────────────────────────────

@router.message(F.document, ~StateFilter(VibeMode.coding))
async def handle_document(message: Message, session: AsyncSession, state: FSMContext):
    current_state = await state.get_state()
    if current_state is not None and current_state != VibeMode.coding:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    provider = await get_active_provider(session, user.id)

    if not provider:
        await message.answer("У тебя нет активного провайдера. Добавь его в ⚙️ Провайдеры.")
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    doc = message.document
    file_name = doc.file_name or "file"
    caption = message.caption or ""

    file_type, content = await read_document_content(message.bot, doc)
    api_key = _get_api_key(provider)

    if file_type == 'text':
        user_prompt = (
            f"{caption}\n\n" if caption else ""
        ) + f"Файл `{file_name}`:\n```\n{content}\n```"

        history = await get_history(session, user.id, provider.id, provider.context_length)
        stream_gen = send_message_stream(provider, history, user_prompt)
        reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user))

        if not reply.startswith("⚠️"):
            await save_messages(session, user.id, provider.id, f"[Файл: {file_name}] {caption}", reply)

    elif file_type == 'image':
        media_type, b64 = content.split('|', 1)
        user_text = caption or "Опиши это изображение."

        history = await get_history(session, user.id, provider.id, provider.context_length)
        history_dicts = [{"role": m.role, "content": m.content} for m in history]
        vision_messages = build_vision_payload(history_dicts, user_text, b64, media_type)

        status_msg = await message.answer("🖼️ <i>Анализирую изображение...</i>", parse_mode="HTML")

        reply = await send_vision_request(
            provider_base_url=provider.base_url,
            provider_api_key=api_key,
            model=provider.model,
            system_prompt=provider.system_prompt or "",
            messages=vision_messages,
            temperature=provider.temperature,
        )

        if not reply.startswith("⚠️"):
            await save_messages(session, user.id, provider.id, f"[Изображение: {file_name}] {caption}", reply)

        await send_non_streaming_reply(status_msg, reply)

    elif file_type == 'zip':
        await message.answer(
            f"📦 Получен архив <code>{file_name}</code>.\n\n"
            "Чтобы импортировать его как проект — перейди в 🖥️ Вайбкодинг и отправь архив там.",
            parse_mode="HTML"
        )

    elif file_type == 'video':
        b64 = content
        user_text = caption or "Опиши это видео. Что на нём происходит?"
        media_type = doc.mime_type or "video/mp4"

        status_msg = await message.answer("🎬 <i>Анализирую видео...</i>", parse_mode="HTML")

        vision_messages = [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{b64}"}},
                {"type": "text", "text": user_text},
            ]
        }]

        reply = await send_vision_request(
            provider_base_url=provider.base_url,
            provider_api_key=api_key,
            model=provider.model,
            system_prompt=provider.system_prompt or "",
            messages=vision_messages,
            temperature=provider.temperature,
        )

        if not reply.startswith("⚠️"):
            await save_messages(session, user.id, provider.id, f"[Видео: {file_name}] {caption}", reply)

        await send_non_streaming_reply(status_msg, reply)

    elif file_type == 'audio':
        url = f"{provider.base_url.rstrip('/')}/audio/transcriptions"
        headers = {"Authorization": f"Bearer {api_key}"}

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    url,
                    headers=headers,
                    files={"file": (file_name, content, f"audio/{file_name.split('.')[-1] if '.' in file_name else 'ogg'}")},
                    data={"model": "whisper-1", "language": "ru"},
                )

            if response.status_code == 200:
                transcript = response.json().get("text", "").strip()
                user_text = f"{caption}\n\nРасшифровка аудио:\n{transcript}" if caption else f"Расшифровка аудио:\n{transcript}"

                history = await get_history(session, user.id, provider.id, provider.context_length)
                reply = await send_message(provider, history, user_text)

                if not reply.startswith("⚠️"):
                    await save_messages(session, user.id, provider.id, f"[Аудио: {file_name}]", reply)

                # Audio gets a reply string, send it directly (no status_msg)
                html_reply = markdown_to_html(reply)
                await async_send_chunks(message, html_reply, delay=0.4, parse_mode="HTML")
            else:
                await message.answer(
                    f"⚠️ Не удалось расшифровать аудио (ошибка {response.status_code}).\n"
                    "Провайдер не поддерживает Whisper."
                )
        except Exception as e:
            logger.exception("Audio transcription failed")
            await message.answer(f"⚠️ Ошибка при расшифровке аудио: {e}")

    else:
        await message.answer(
            f"📎 Файл <code>{file_name}</code> получен, но этот тип не поддерживается напрямую.\n"
            "Попробуй отправить .txt, .py, .js, .md или изображение.",
            parse_mode="HTML"
        )


# ──────────────────────────────────────
# Фото в вайб-режиме → vision + контекст проекта
# ──────────────────────────────────────

@router.message(StateFilter(VibeMode.coding), F.photo)
async def vibe_handle_photo(message: Message, session: AsyncSession, state: FSMContext):
    """Фото в вайб-режиме — анализирует с учётом контекста проекта."""
    from handlers.vibe import get_vibe_session, get_project_by_id, load_history, save_history, build_system_prompt
    from services.vibe import parse_ai_response, get_project_tree
    from keyboards.menus import vibe_coding_menu

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    provider = await get_active_provider(session, user.id)

    if not provider:
        await message.answer("У тебя нет активного провайдера.")
        return

    vibe = await get_vibe_session(session, user.id)
    if not vibe:
        await message.answer("Нет активного проекта.", reply_markup=vibe_menu())
        return

    project = await get_project_by_id(session, vibe.project_id, user.id)
    if not project:
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    if not message.photo:
        return
    photo = message.photo[-1]
    img_bytes, error = await _download_media(message.bot, photo.file_id)
    if error:
        await message.answer(f"⚠️ {error}")
        return

    b64 = base64.b64encode(img_bytes).decode('utf-8')
    caption = message.caption or "Что ты видишь на этом изображении? Как это можно применить в проекте?"

    system_prompt = build_system_prompt(project)
    history = load_history(vibe)

    vision_messages = [{"role": "system", "content": system_prompt}]
    vision_messages.extend(history)
    vision_messages.append({
        "role": "user",
        "content": [
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
            {"type": "text", "text": caption}
        ]
    })

    status_msg = await message.answer("🖼️ <i>Анализирую изображение в контексте проекта...</i>", parse_mode="HTML")

    api_key = _get_api_key(provider)
    raw_reply = await send_vision_request(
        provider_base_url=provider.base_url,
        provider_api_key=api_key,
        model=provider.model,
        system_prompt="",
        messages=vision_messages,
        temperature=provider.temperature,
    )

    await status_msg.delete()

    parsed_text, created_files = parse_ai_response(raw_reply, project.path)

    history.append({"role": "user", "content": f"[Фото] {caption}"})
    if not raw_reply.startswith("⚠️"):
        history.append({"role": "assistant", "content": raw_reply})
    await save_history(session, vibe, history)

    if created_files:
        tree = get_project_tree(project.path)
        parsed_text += f"\n\n📂 Структура:\n<pre>{tree}</pre>"

    html_reply = markdown_to_html(parsed_text)
    await async_send_chunks(message, html_reply, delay=0.4, parse_mode="HTML", reply_markup=vibe_coding_menu())


# ──────────────────────────────────────
# Голосовые в вайб-режиме
# ──────────────────────────────────────

@router.message(StateFilter(VibeMode.coding), F.voice)
async def vibe_handle_voice(message: Message, session: AsyncSession, state: FSMContext):
    """Голосовое в вайб-режиме → транскрипция → кодинг-чат."""
    from handlers.vibe import vibe_chat
    from keyboards.menus import vibe_coding_menu

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    provider = await get_active_provider(session, user.id)

    if not provider:
        await message.answer("У тебя нет активного провайдера.")
        return

    await message.bot.send_chat_action(message.chat.id, "typing")
    api_key = _get_api_key(provider)

    transcript = await transcribe_voice(
        bot=message.bot,
        voice=message.voice,
        provider_base_url=provider.base_url,
        provider_api_key=api_key,
    )

    if transcript.startswith("⚠️"):
        await message.answer(
            f"{transcript}\n\nWhisper недоступен. Напиши текстом.",
        )
        return

    await message.answer(
        f"🎤 <i>Расшифровка:</i> {transcript}",
        parse_mode="HTML"
    )

    # Подменяем message.text и передаём в вайб-чат
    message.text = transcript
    await vibe_chat(message, session, state)
