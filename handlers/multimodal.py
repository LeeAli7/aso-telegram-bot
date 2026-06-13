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
    get_history, save_messages,
    markdown_to_html, split_text, stream_and_send, async_send_chunks,
    send_non_streaming_reply,
)
from services.multimodal import (
    download_as_base64, get_image_media_type,
    build_vision_payload, transcribe_voice,
    read_document_content, send_vision_request,
    resolve_modality_provider, MODALITY_MAP,
)
from services.translations import tr, get_lang
from services.ai_client import send_message, send_message_stream
from states.vibe import VibeMode
from keyboards.menus import vibe_menu

router = Router()
logger = logging.getLogger(__name__)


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
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = get_lang(user)
    model = await resolve_modality_provider(session, user.id, "photo")

    if not model:
        await message.answer(
            tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_vision"))
        )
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

    history = await get_history(session, user.id, model.provider.id, model.context_length)
    history_dicts = [{"role": m.role, "content": m.content} for m in history]

    vision_messages = build_vision_payload(history_dicts, caption, b64, "image/jpeg")

    status_msg = await message.answer("🖼️ <i>Анализирую изображение...</i>", parse_mode="HTML")

    reply = await send_vision_request(
        provider_base_url=model.provider.base_url,
        provider_api_key=model.get_api_key(),
        model=model.model_name,
        system_prompt=model.system_prompt or "",
        messages=vision_messages,
        temperature=model.temperature,
    )

    if not reply.startswith("⚠️"):
        await save_messages(session, user.id, model.provider.id, f"[Фото] {caption}", reply)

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
    lang = get_lang(user)
    model = await resolve_modality_provider(session, user.id, "voice")

    if not model:
        await message.answer(
            tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_stt"))
        )
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    transcript = await transcribe_voice(
        bot=message.bot,
        voice=message.voice,
        provider_base_url=model.provider.base_url,
        provider_api_key=model.get_api_key(),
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

    history = await get_history(session, user.id, model.provider.id, model.context_length)
    stream_gen = send_message_stream(model.provider, history, transcript, model=model)
    reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user))

    if not reply.startswith("⚠️"):
        await save_messages(session, user.id, model.provider.id, f"[Голосовое] {transcript}", reply)


# ──────────────────────────────────────
# GIF / анимации
# ──────────────────────────────────────

@router.message(F.animation, ~StateFilter(VibeMode.coding))
async def handle_animation(message: Message, session: AsyncSession, state: FSMContext):
    current_state = await state.get_state()
    if current_state is not None and current_state != VibeMode.coding:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = get_lang(user)
    model = await resolve_modality_provider(session, user.id, "animation")

    if not model:
        await message.answer(
            tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_vision"))
        )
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

    vision_messages = [{
        "role": "user",
        "content": [
            {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{b64}"}},
            {"type": "text", "text": caption},
        ]
    }]

    reply = await send_vision_request(
        provider_base_url=model.provider.base_url,
        provider_api_key=model.get_api_key(),
        model=model.model_name,
        system_prompt=model.system_prompt or "",
        messages=vision_messages,
        temperature=model.temperature,
    )

    if not reply.startswith("⚠️"):
        await save_messages(session, user.id, model.provider.id, f"[GIF] {caption}", reply)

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
    lang = get_lang(user)
    model = await resolve_modality_provider(session, user.id, "video")

    if not model:
        await message.answer(
            tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_vision"))
        )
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

        vision_messages = [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{b64}"}},
                {"type": "text", "text": prompt},
            ]
        }]

        reply = await send_vision_request(
            provider_base_url=model.provider.base_url,
            provider_api_key=model.get_api_key(),
            model=model.model_name,
            system_prompt=model.system_prompt or "",
            messages=vision_messages,
            temperature=model.temperature,
        )

        if not reply.startswith("⚠️"):
            await save_messages(session, user.id, model.provider.id, f"[Видео] {caption}", reply)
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
    lang = get_lang(user)
    model = await resolve_modality_provider(session, user.id, "video_note")

    if not model:
        await message.answer(
            tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_vision"))
        )
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    video_note = message.video_note
    img_bytes, error = await _download_media(message.bot, video_note.file_id)
    if error:
        await message.answer(f"⚠️ {error}")
        return

    b64 = base64.b64encode(img_bytes).decode('utf-8')

    status_msg = await message.answer("🎬 <i>Анализирую видеосообщение...</i>", parse_mode="HTML")

    vision_messages = [{
        "role": "user",
        "content": [
            {"type": "image_url", "image_url": {"url": f"data:video/mp4;base64,{b64}"}},
            {"type": "text", "text": "Опиши это видеосообщение. Что на нём происходит?"},
        ]
    }]

    reply = await send_vision_request(
        provider_base_url=model.provider.base_url,
        provider_api_key=model.get_api_key(),
        model=model.model_name,
        system_prompt=model.system_prompt or "",
        messages=vision_messages,
        temperature=model.temperature,
    )

    if not reply.startswith("⚠️"):
        await save_messages(session, user.id, model.provider.id, "[Видеосообщение]", reply)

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
    lang = get_lang(user)
    model = await resolve_modality_provider(session, user.id, "document")

    if not model:
        await message.answer(
            tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_documents"))
        )
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    doc = message.document
    file_name = doc.file_name or "file"
    caption = message.caption or ""

    file_type, content = await read_document_content(message.bot, doc)

    if file_type == 'text':
        user_prompt = (
            f"{caption}\n\n" if caption else ""
        ) + f"Файл `{file_name}`:\n```\n{content}\n```"

        history = await get_history(session, user.id, model.provider.id, model.context_length)
        stream_gen = send_message_stream(model.provider, history, user_prompt, model=model)
        reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user))

        if not reply.startswith("⚠️"):
            await save_messages(session, user.id, model.provider.id, f"[Файл: {file_name}] {caption}", reply)

    elif file_type == 'image':
        media_type, b64 = content.split('|', 1)
        user_text = caption or "Опиши это изображение."

        history = await get_history(session, user.id, model.provider.id, model.context_length)
        history_dicts = [{"role": m.role, "content": m.content} for m in history]
        vision_messages = build_vision_payload(history_dicts, user_text, b64, media_type)

        status_msg = await message.answer("🖼️ <i>Анализирую изображение...</i>", parse_mode="HTML")

        reply = await send_vision_request(
            provider_base_url=model.provider.base_url,
            provider_api_key=model.get_api_key(),
            model=model.model_name,
            system_prompt=model.system_prompt or "",
            messages=vision_messages,
            temperature=model.temperature,
        )

        if not reply.startswith("⚠️"):
            await save_messages(session, user.id, model.provider.id, f"[Изображение: {file_name}] {caption}", reply)

        await send_non_streaming_reply(status_msg, reply)

    elif file_type == 'zip':
        await message.answer(
            f"📦 Получен архив <code>{file_name}</code>.\n\n"
            "Чтобы импортировать его как проект — перейди в Вайбкодинг и отправь архив там.",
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
            provider_base_url=model.provider.base_url,
            provider_api_key=model.get_api_key(),
            model=model.model_name,
            system_prompt=model.system_prompt or "",
            messages=vision_messages,
            temperature=model.temperature,
        )

        if not reply.startswith("⚠️"):
            await save_messages(session, user.id, model.provider.id, f"[Видео: {file_name}] {caption}", reply)

        await send_non_streaming_reply(status_msg, reply)

    elif file_type == 'audio':
        url = f"{model.provider.base_url.rstrip('/')}/audio/transcriptions"
        headers = {"Authorization": f"Bearer {model.get_api_key()}"}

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

                history = await get_history(session, user.id, model.provider.id, model.context_length)
                reply = await send_message(model.provider, history, user_text, model=model)

                if not reply.startswith("⚠️"):
                    await save_messages(session, user.id, model.provider.id, f"[Аудио: {file_name}]", reply)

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

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = get_lang(user)
    model_obj = await resolve_modality_provider(session, user.id, "photo")

    if not model_obj:
        await message.answer(
            tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_vision"))
        )
        return

    vibe_sesh = await get_vibe_session(session, user.id)
    if not vibe_sesh or not vibe_sesh.active_project:
        await message.answer("❌ Нет активного проекта в вайб-режиме.")
        return

    project = await get_project_by_id(session, vibe_sesh.active_project, user.id)
    if not project:
        await message.answer("❌ Проект не найден.")
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    photo = message.photo[-1]
    caption = message.caption or "Опиши это изображение в контексте проекта."

    img_bytes, error = await _download_media(message.bot, photo.file_id)
    if error:
        await message.answer(f"⚠️ {error}")
        return

    b64 = base64.b64encode(img_bytes).decode('utf-8')

    status_msg = await message.answer("🖼️ <i>Анализирую изображение в контексте проекта...</i>", parse_mode="HTML")

    # Build project context
    project_context = ""
    try:
        project_context = await get_project_tree(project)
    except Exception:
        pass

    system_prompt = await build_system_prompt(project, model_obj.system_prompt or "")
    full_caption = f"{project_context}\n\nПользователь прислал изображение с подписью: {caption}"

    vision_messages = [{
        "role": "user",
        "content": [
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
            {"type": "text", "text": full_caption},
        ]
    }]

    reply = await send_vision_request(
        provider_base_url=model_obj.provider.base_url,
        provider_api_key=model_obj.get_api_key(),
        model=model_obj.model_name,
        system_prompt=system_prompt,
        messages=vision_messages,
        temperature=model_obj.temperature,
    )

    # Parse response for vibe mode
    parsed = parse_ai_response(reply)
    if parsed.get("messages"):
        await message.answer(parsed["messages"][:4000], reply_markup=vibe_menu(lang))
    else:
        await message.answer(reply[:4000], reply_markup=vibe_menu(lang))

    await save_history(session, vibe_sesh.id, f"[Фото] {caption}", reply)
    await status_msg.delete()


# ──────────────────────────────────────
# Голосовые в вайб-режиме
# ──────────────────────────────────────

@router.message(StateFilter(VibeMode.coding), F.voice)
async def vibe_handle_voice(message: Message, session: AsyncSession, state: FSMContext):
    """Голосовое в вайб-режиме — транскрипция + контекст проекта."""
    from handlers.vibe import get_vibe_session, load_history, save_history, build_system_prompt
    from services.vibe import parse_ai_response

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = get_lang(user)
    model_obj = await resolve_modality_provider(session, user.id, "voice")

    if not model_obj:
        await message.answer(
            tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_stt"))
        )
        return

    vibe_sesh = await get_vibe_session(session, user.id)
    if not vibe_sesh or not vibe_sesh.active_project:
        await message.answer("❌ Нет активного проекта в вайб-режиме.")
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    transcript = await transcribe_voice(
        bot=message.bot,
        voice=message.voice,
        provider_base_url=model_obj.provider.base_url,
        provider_api_key=model_obj.get_api_key(),
    )

    if transcript.startswith("⚠️"):
        await message.answer(f"{transcript}")
        return

    await message.answer(f"🎤 <i>Расшифровка:</i> {transcript}", parse_mode="HTML")
    await asyncio.sleep(0.3)
    await message.bot.send_chat_action(message.chat.id, "typing")

    history = await load_history(session, vibe_sesh.id)
    stream_gen = send_message_stream(model_obj.provider, history, transcript, model=model_obj)
    reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user))

    await save_history(session, vibe_sesh.id, f"[Голосовое] {transcript}", reply)
