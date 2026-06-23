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
from sqlalchemy import select

from database.models import Provider, Model

from handlers.common import get_or_create_user, is_reasoning_enabled, is_savereasoning_enabled
from handlers.chat import (
    get_history, save_messages,
    markdown_to_html, split_text, stream_and_send, async_send_chunks,
    send_non_streaming_reply, clean_think_tags,
)
from services.multimodal import (
    download_as_base64, get_image_media_type,
    build_vision_payload, transcribe_voice,
    read_document_content, send_vision_request, send_vision_request_stream,
    resolve_modality_endpoint, get_main_chat_model,
    check_main_provider_capability, MODALITY_MAP,
)
from services.translations import tr, get_lang
from services.ai_client import send_message, send_message_stream
from states.vibe import VibeMode
from keyboards.menus import vibe_menu


# ─── TTS helper ────────────────────────────────────────────────


async def _send_tts_voice(message: Message, text: str, tts_model, lang: str = "ru") -> None:
    """Convert text to voice via TTS endpoint and send as voice message."""
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{tts_model.provider.base_url.rstrip('/')}/audio/speech",
                headers={
                    "Authorization": f"Bearer {tts_model.provider.get_api_key()}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": tts_model.model_name,
                    "input": text[:4096],
                    "voice": "diana",
                    "response_format": "wav",
                },
            )
        if response.status_code == 200:
            voice_bytes = response.content
            from aiogram.types import BufferedInputFile
            await message.answer_voice(
                BufferedInputFile(voice_bytes, filename="response.ogg"),
                caption=tr(lang, "tts_response_caption"),
            )
        else:
            logger.warning("TTS request returned %d: %s", response.status_code, response.text[:200])
    except Exception as e:
        logger.warning("TTS failed: %s", e)


router = Router()
logger = logging.getLogger(__name__)


async def _download_media(bot, file_id, lang: str = "ru") -> tuple[bytes, str | None]:
    """Скачивает медиа-файл. Возвращает (bytes, error_message)."""
    try:
        tg_file = await bot.get_file(file_id)
        buf = io.BytesIO()
        await bot.download_file(tg_file.file_path, destination=buf)
        return buf.getvalue(), None
    except TelegramBadRequest:
        return b'', tr(lang, "file_unavailable")
    except Exception as e:
        logger.exception("Media download failed")
        return b'', tr(lang, "download_error", error=e)


# ──────────────────────────────────────
# Фото
# ──────────────────────────────────────

@router.message(F.photo, ~StateFilter(VibeMode.coding))
async def handle_photo(message: Message, session: AsyncSession, state: FSMContext):
    current_state = await state.get_state()
    if current_state == VibeMode.coding:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = get_lang(user)

    if not message.photo:
        await message.answer(tr(lang, "failed_get_photo"))
        return
    photo = message.photo[-1]
    img_bytes, error = await _download_media(message.bot, photo.file_id, lang)
    if error:
        await message.answer(f" {error}")
        return
    b64 = base64.b64encode(img_bytes).decode('utf-8')
    caption = message.caption or tr(lang, "mm_default_photo_prompt")

    # ── Phase 1: Try main provider directly ───────────────
    main_chat = await get_main_chat_model(session, user.id)
    if main_chat:
        main_provider, main_model = main_chat
        await message.bot.send_chat_action(message.chat.id, "typing")
        history = await get_history(session, user.id, main_provider.id, main_model.context_length)
        history_dicts = [{"role": m.role, "content": m.content} for m in history]
        vision_messages = build_vision_payload(history_dicts, caption, b64, "image/jpeg")

        stream_gen = send_vision_request_stream(
            provider_base_url=main_provider.base_url,
            provider_api_key=main_provider.get_api_key(),
            model=main_model.model_name,
            system_prompt=main_model.system_prompt or "",
            messages=vision_messages,
            temperature=main_model.temperature,
            lang=lang,
        )
        reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user), save_reasoning=is_savereasoning_enabled(user), lang=lang)
        if not reply.startswith("[!]"):
            await save_messages(session, user.id, main_provider.id, f"[Фото] {caption}", reply)
            return

    # ── Phase 2: Try specialised vision model ─────────────
    vision_model = await resolve_modality_endpoint(session, user.id, "photo")
    if vision_model:
        await message.bot.send_chat_action(message.chat.id, "typing")
        vision_messages = [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                {"type": "text", "text": f"Describe what you see in this image concisely. User's question: {caption}"},
            ]
        }]
        status_msg = await message.answer(tr(lang, "analyzing_image"), parse_mode="HTML")
        description = await send_vision_request(
            provider_base_url=vision_model.provider.base_url,
            provider_api_key=vision_model.provider.get_api_key(),
            model=vision_model.model_name,
            system_prompt="",
            messages=vision_messages,
            temperature=0.3,
            lang=lang,
        )
        if description.startswith("[!]"):
            await send_non_streaming_reply(status_msg, description)
            return
        await status_msg.delete()

        # Clean <think> tags from description before passing to main provider
        clean_desc = description
        if '<think>' in clean_desc:
            import re as _re
            clean_desc = _re.sub(r'<think>.*?</think>', '', clean_desc, flags=_re.DOTALL).strip()

        main_chat = await get_main_chat_model(session, user.id)
        if not main_chat:
            await message.answer(tr(lang, "no_active_provider"))
            return
        main_provider, main_model = main_chat
        user_prompt = (
            f"[Image description: {clean_desc}]\n\n"
            f"User's question: {caption}"
        )
        history = await get_history(session, user.id, main_provider.id, main_model.context_length)
        stream_gen = send_message_stream(main_provider, history, user_prompt, model=main_model, lang=lang)
        reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user), save_reasoning=is_savereasoning_enabled(user), lang=lang)
        if not reply.startswith("[!]"):
            await save_messages(
                session, user.id, main_provider.id,
                f"[Фото] {caption} | Vision: {description[:200]}", reply
            )
        return

    # ── Nothing works ─────────────────────────────────────
    await message.answer(
        tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_vision"))
    )


# ──────────────────────────────────────
# Голосовые сообщения
# ──────────────────────────────────────

@router.message(F.voice, ~StateFilter(VibeMode.coding))
async def handle_voice(message: Message, session: AsyncSession, state: FSMContext):
    current_state = await state.get_state()
    if current_state == VibeMode.coding:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = get_lang(user)

    # ── Phase 1: Transcribe ──────────────────────────
    # Try main provider STT first, then fall back to specialised
    main_stt = await check_main_provider_capability(session, user.id, "stt")
    if main_stt:
        main_prov, main_mod = main_stt
        transcript = await transcribe_voice(
            bot=message.bot,
            voice=message.voice,
            provider_base_url=main_prov.base_url,
            provider_api_key=main_prov.get_api_key(),
            model=main_mod.model_name,
            lang=lang,
        )
    else:
        stt_model = await resolve_modality_endpoint(session, user.id, "stt")
        if stt_model:
            transcript = await transcribe_voice(
                bot=message.bot,
                voice=message.voice,
                provider_base_url=stt_model.provider.base_url,
                provider_api_key=stt_model.provider.get_api_key(),
                model=stt_model.model_name,
                lang=lang,
            )
        else:
            await message.answer(
                tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_stt"))
            )
            return

    if transcript.startswith("[!]"):
        await message.answer(
            f"{transcript}\n\n"
            + tr(lang, "whisper_unavailable")
        )
        return

    # Show user the transcript
    await message.answer(
        tr(lang, "transcription_label") + " " + transcript,
        parse_mode="HTML"
    )
    await asyncio.sleep(0.3)

    # ── Phase 2: Chat response via MAIN provider ─────
    main_chat = await get_main_chat_model(session, user.id)
    if not main_chat:
        await message.answer(tr(lang, "no_active_provider"))
        return

    main_provider, main_model = main_chat
    await message.bot.send_chat_action(message.chat.id, "typing")
    history = await get_history(session, user.id, main_provider.id, main_model.context_length)
    stream_gen = send_message_stream(main_provider, history, transcript, model=main_model, lang=lang)
    reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user), save_reasoning=is_savereasoning_enabled(user), lang=user.language or "ru")

    if not reply.startswith("[!]"):
        await save_messages(session, user.id, main_provider.id, f"[Голосовое] {transcript}", reply)

        # ── Optional: TTS voice reply ─────────────────
        tts_model = await resolve_modality_endpoint(session, user.id, "tts")
        if tts_model:
            await _send_tts_voice(message, reply, tts_model, lang)


# ──────────────────────────────────────
# GIF / анимации
# ──────────────────────────────────────

@router.message(F.animation, ~StateFilter(VibeMode.coding))
async def handle_animation(message: Message, session: AsyncSession, state: FSMContext):
    current_state = await state.get_state()
    if current_state == VibeMode.coding:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = get_lang(user)

    anim = message.animation
    img_bytes, error = await _download_media(message.bot, anim.file_id, lang)
    if error:
        await message.answer(f" {error}")
        return
    b64 = base64.b64encode(img_bytes).decode('utf-8')
    media_type = anim.mime_type or "video/mp4"
    caption = message.caption or tr(lang, "mm_default_animation_prompt")

    # ── Phase 1: Try main provider directly ───────────────
    main_chat = await get_main_chat_model(session, user.id)
    if main_chat:
        main_provider, main_model = main_chat
        await message.bot.send_chat_action(message.chat.id, "typing")
        vision_messages = [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{b64}"}},
                {"type": "text", "text": caption},
            ]
        }]
        stream_gen = send_vision_request_stream(
            provider_base_url=main_provider.base_url,
            provider_api_key=main_provider.get_api_key(),
            model=main_model.model_name,
            system_prompt=main_model.system_prompt or "",
            messages=vision_messages,
            temperature=main_model.temperature,
            lang=lang,
        )
        reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user), save_reasoning=is_savereasoning_enabled(user), lang=lang)
        if not reply.startswith("[!]"):
            await save_messages(session, user.id, main_provider.id, f"[GIF] {caption}", reply)
            return

    # ── Phase 2: Try specialised vision model ─────────────
    vision_model = await resolve_modality_endpoint(session, user.id, "photo")
    if vision_model:
        await message.bot.send_chat_action(message.chat.id, "typing")
        vision_messages = [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{b64}"}},
                {"type": "text", "text": f"Describe what you see in this animation concisely. User's question: {caption}"},
            ]
        }]
        status_msg = await message.answer(tr(lang, "analyzing_animation"), parse_mode="HTML")
        description = await send_vision_request(
            provider_base_url=vision_model.provider.base_url,
            provider_api_key=vision_model.provider.get_api_key(),
            model=vision_model.model_name,
            system_prompt="",
            messages=vision_messages,
            temperature=0.3,
            lang=lang,
        )
        if description.startswith("[!]"):
            await send_non_streaming_reply(status_msg, description)
            return
        await status_msg.delete()

        main_chat = await get_main_chat_model(session, user.id)
        if not main_chat:
            await message.answer(tr(lang, "no_active_provider"))
            return
        main_provider, main_model = main_chat
        user_prompt = f"[Animation description: {description}]\n\nUser's question: {caption}"
        history = await get_history(session, user.id, main_provider.id, main_model.context_length)
        stream_gen = send_message_stream(main_provider, history, user_prompt, model=main_model, lang=lang)
        reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user), save_reasoning=is_savereasoning_enabled(user), lang=lang)
        if not reply.startswith("[!]"):
            await save_messages(session, user.id, main_provider.id, f"[Видео] {caption} | Vision: {description[:200]}", reply)
        return

    # ── Nothing works ─────────────────────────────────────
    await message.answer(
        tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_vision"))
    )


# ──────────────────────────────────────
# Видео
# ──────────────────────────────────────

@router.message(F.video, ~StateFilter(VibeMode.coding))
async def handle_video(message: Message, session: AsyncSession, state: FSMContext):
    current_state = await state.get_state()
    if current_state == VibeMode.coding:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = get_lang(user)

    video = message.video
    caption = message.caption or ""
    video_bytes, error = await _download_media(message.bot, video.file_id, lang)
    if error:
        await message.answer(f" {error}")
        return

    if len(video_bytes) > 15 * 1024 * 1024:
        await message.answer(tr(lang, "video_too_large"))
        return

    b64 = base64.b64encode(video_bytes).decode('utf-8')
    media_type = video.mime_type or "video/mp4"

    # ── Phase 1: Try main provider directly ───────────────
    main_chat = await get_main_chat_model(session, user.id)
    if main_chat:
        main_provider, main_model = main_chat
        await message.bot.send_chat_action(message.chat.id, "typing")
        prompt = caption or tr(lang, "mm_default_video_prompt")
        vision_messages = [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{b64}"}},
                {"type": "text", "text": prompt},
            ]
        }]
        stream_gen = send_vision_request_stream(
            provider_base_url=main_provider.base_url,
            provider_api_key=main_provider.get_api_key(),
            model=main_model.model_name,
            system_prompt=main_model.system_prompt or "",
            messages=vision_messages,
            temperature=main_model.temperature,
            lang=lang,
        )
        reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user), save_reasoning=is_savereasoning_enabled(user), lang=lang)
        if not reply.startswith("[!]"):
            await save_messages(session, user.id, main_provider.id, f"[Видео] {caption}", reply)
            return

    # ── Phase 2: Try specialised vision model ─────────────
    vision_model = await resolve_modality_endpoint(session, user.id, "video")
    if vision_model:
        await message.bot.send_chat_action(message.chat.id, "typing")
        vision_messages = [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{b64}"}},
                {"type": "text", "text": f"Describe what you see in this video concisely. User's question: {caption}"},
            ]
        }]
        status_msg = await message.answer(tr(lang, "analyzing_video"), parse_mode="HTML")
        description = await send_vision_request(
            provider_base_url=vision_model.provider.base_url,
            provider_api_key=vision_model.provider.get_api_key(),
            model=vision_model.model_name,
            system_prompt="",
            messages=vision_messages,
            temperature=0.3,
            lang=lang,
        )
        if description.startswith("[!]"):
            await send_non_streaming_reply(status_msg, description)
            return
        await status_msg.delete()

        main_chat = await get_main_chat_model(session, user.id)
        if not main_chat:
            await message.answer(tr(lang, "no_active_provider"))
            return
        main_provider, main_model = main_chat
        user_prompt = f"[Video description: {description}]\n\nUser's question: {caption}"
        history = await get_history(session, user.id, main_provider.id, main_model.context_length)
        stream_gen = send_message_stream(main_provider, history, user_prompt, model=main_model, lang=lang)
        reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user), save_reasoning=is_savereasoning_enabled(user), lang=lang)
        if not reply.startswith("[!]"):
            await save_messages(session, user.id, main_provider.id, f"[Видео] {caption} | Vision: {description[:200]}", reply)
        return

    # ── Nothing works ─────────────────────────────────────
    await message.answer(
        tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_video"))
    )


# ──────────────────────────────────────
# Видеосообщения (кружки)
# ──────────────────────────────────────

@router.message(F.video_note, ~StateFilter(VibeMode.coding))
async def handle_video_note(message: Message, session: AsyncSession, state: FSMContext):
    current_state = await state.get_state()
    if current_state == VibeMode.coding:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = get_lang(user)

    video_note = message.video_note
    img_bytes, error = await _download_media(message.bot, video_note.file_id, lang)
    if error:
        await message.answer(f" {error}")
        return

    b64 = base64.b64encode(img_bytes).decode('utf-8')

    # ── Phase 1: Try main provider directly ───────────────
    main_chat = await get_main_chat_model(session, user.id)
    if main_chat:
        main_provider, main_model = main_chat
        await message.bot.send_chat_action(message.chat.id, "typing")
        vision_messages = [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:video/mp4;base64,{b64}"}},
                {"type": "text", "text": tr(lang, "mm_default_video_note_prompt")},
            ]
        }]
        stream_gen = send_vision_request_stream(
            provider_base_url=main_provider.base_url,
            provider_api_key=main_provider.get_api_key(),
            model=main_model.model_name,
            system_prompt=main_model.system_prompt or "",
            messages=vision_messages,
            temperature=main_model.temperature,
            lang=lang,
        )
        reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user), save_reasoning=is_savereasoning_enabled(user), lang=lang)
        if not reply.startswith("[!]"):
            await save_messages(session, user.id, main_provider.id, "[Видеосообщение]", reply)
            return

    # ── Phase 2: Try specialised vision model ─────────────
    vision_model = await resolve_modality_endpoint(session, user.id, "video")
    if vision_model:
        await message.bot.send_chat_action(message.chat.id, "typing")
        vision_messages = [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:video/mp4;base64,{b64}"}},
                {"type": "text", "text": "Describe what you see in this video message concisely."},
            ]
        }]
        status_msg = await message.answer(tr(lang, "analyzing_video_note"), parse_mode="HTML")
        description = await send_vision_request(
            provider_base_url=vision_model.provider.base_url,
            provider_api_key=vision_model.provider.get_api_key(),
            model=vision_model.model_name,
            system_prompt="",
            messages=vision_messages,
            temperature=0.3,
            lang=lang,
        )
        if description.startswith("[!]"):
            await send_non_streaming_reply(status_msg, description)
            return
        await status_msg.delete()

        main_chat = await get_main_chat_model(session, user.id)
        if not main_chat:
            await message.answer(tr(lang, "no_active_provider"))
            return
        main_provider, main_model = main_chat
        user_prompt = f"[Video message description: {description}]"
        history = await get_history(session, user.id, main_provider.id, main_model.context_length)
        stream_gen = send_message_stream(main_provider, history, user_prompt, model=main_model, lang=lang)
        reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user), save_reasoning=is_savereasoning_enabled(user), lang=lang)
        if not reply.startswith("[!]"):
            await save_messages(session, user.id, main_provider.id, f"[Видеосообщение] | Vision: {description[:200]}", reply)
        return

    # ── Nothing works ─────────────────────────────────────
    await message.answer(
        tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_video"))
    )


# ──────────────────────────────────────
# Документы / файлы
# ──────────────────────────────────────

@router.message(F.document, ~StateFilter(VibeMode.coding))
async def handle_document(message: Message, session: AsyncSession, state: FSMContext):
    current_state = await state.get_state()
    if current_state == VibeMode.coding:
        return

    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = get_lang(user)

    # Используем активную модель основного провайдера (без модальности)
    provider_result = await session.execute(
        select(Provider).where(
            (Provider.user_id == user.id) | (Provider.is_system == True),
            Provider.is_active == True,
        )
    )
    provider = provider_result.scalar_one_or_none()
    if not provider or not provider.active_model:
        await message.answer(
            tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_documents"))
        )
        return
    model = provider.active_model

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
        stream_gen = send_message_stream(model.provider, history, user_prompt, model=model, lang=lang)
        reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user), save_reasoning=is_savereasoning_enabled(user), lang=user.language or "ru")

        if not reply.startswith("[!]"):
            await save_messages(session, user.id, model.provider.id, f"[Файл: {file_name}] {caption}", reply)

    elif file_type == 'image':
        media_type, b64 = content.split('|', 1)
        user_text = caption or tr(lang, "mm_default_photo_prompt")

        history = await get_history(session, user.id, model.provider.id, model.context_length)
        history_dicts = [{"role": m.role, "content": m.content} for m in history]
        vision_messages = build_vision_payload(history_dicts, user_text, b64, media_type)

        status_msg = await message.answer(tr(lang, "analyzing_image"), parse_mode="HTML")

        reply = await send_vision_request(
            provider_base_url=model.provider.base_url,
            provider_api_key=model.get_api_key(),
            model=model.model_name,
            system_prompt=model.system_prompt or "",
            messages=vision_messages,
            temperature=model.temperature,
        )

        if not reply.startswith("[!]"):
            await save_messages(session, user.id, model.provider.id, f"[Изображение: {file_name}] {caption}", reply)

        await send_non_streaming_reply(status_msg, reply)

    elif file_type == 'zip':
        await message.answer(
            tr(lang, "archive_received", file_name=file_name),
            parse_mode="HTML"
        )

    elif file_type == 'video':
        b64 = content
        user_text = caption or tr(lang, "mm_default_video_prompt_short")
        media_type = doc.mime_type or "video/mp4"

        status_msg = await message.answer(tr(lang, "analyzing_video"), parse_mode="HTML")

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

        if not reply.startswith("[!]"):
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
                trans_header = tr(lang, "mm_audio_transcript_header", transcript=transcript)
                user_text = f"{caption}\n\n{trans_header}" if caption else trans_header

                history = await get_history(session, user.id, model.provider.id, model.context_length)
                reply = await send_message(model.provider, history, user_text, model=model, lang=lang)

                if not reply.startswith("[!]"):
                    await save_messages(session, user.id, model.provider.id, f"[Аудио: {file_name}]", reply)

                html_reply = markdown_to_html(reply)
                await async_send_chunks(message, html_reply, delay=0.4, parse_mode="HTML")
            else:
                await message.answer(
                    tr(lang, "audio_transcription_failed", status_code=response.status_code)
                )
        except Exception as e:
            logger.exception("Audio transcription failed")
            await message.answer(tr(lang, "audio_transcription_error", error=e))

    else:
        await message.answer(
            tr(lang, "unsupported_file", file_name=file_name),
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

    vibe_sesh = await get_vibe_session(session, user.id)
    if not vibe_sesh or not vibe_sesh.active_project:
        await message.answer(tr(lang, "vibe_no_active_project"))
        return

    project = await get_project_by_id(session, vibe_sesh.active_project, user.id)
    if not project:
        await message.answer(tr(lang, "vibe_project_not_found"))
        return

    # ── Phase 1: Get vision model ───────────────────
    vision_model = await resolve_modality_endpoint(session, user.id, "photo")
    if not vision_model:
        main_cap = await check_main_provider_capability(session, user.id, "photo")
        if main_cap:
            vision_model = main_cap[1]
        else:
            await message.answer(
                tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_vision"))
            )
            return

    await message.bot.send_chat_action(message.chat.id, "typing")

    photo = message.photo[-1]
    caption = message.caption or tr(lang, "mm_default_vibe_image_prompt")

    img_bytes, error = await _download_media(message.bot, photo.file_id, lang)
    if error:
        await message.answer(f" {error}")
        return

    b64 = base64.b64encode(img_bytes).decode('utf-8')

    status_msg = await message.answer(tr(lang, "analyzing_image_project"), parse_mode="HTML")

    # Build project context
    project_context = ""
    try:
        project_context = get_project_tree(project.path, lang=lang)
    except Exception:
        pass

    system_prompt = build_system_prompt(project, lang=lang)
    full_caption = f"{project_context}\n\nПользователь прислал изображение с подписью: {caption}"

    vision_messages = [{
        "role": "user",
        "content": [
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
            {"type": "text", "text": full_caption},
        ]
    }]

    reply = await send_vision_request(
        provider_base_url=vision_model.provider.base_url,
        provider_api_key=vision_model.provider.get_api_key(),
        model=vision_model.model_name,
        system_prompt=system_prompt,
        messages=vision_messages,
        temperature=0.3,
        lang=lang,
    )

    # Parse response for vibe mode
    parsed = parse_ai_response(reply, lang=lang)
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

    vibe_sesh = await get_vibe_session(session, user.id)
    if not vibe_sesh or not vibe_sesh.active_project:
        await message.answer(tr(lang, "vibe_no_active_project"))
        return

    # ── Phase 1: Transcribe ──────────────────────────
    stt_model = await resolve_modality_endpoint(session, user.id, "stt")
    if stt_model:
        transcript = await transcribe_voice(
            bot=message.bot,
            voice=message.voice,
            provider_base_url=stt_model.provider.base_url,
            provider_api_key=stt_model.provider.get_api_key(),
            model=stt_model.model_name,
            lang=lang,
        )
    else:
        main_chat = await get_main_chat_model(session, user.id)
        if main_chat and main_chat[1].supports_stt:
            main_prov, main_mod = main_chat
            transcript = await transcribe_voice(
                bot=message.bot,
                voice=message.voice,
                provider_base_url=main_prov.base_url,
                provider_api_key=main_prov.get_api_key(),
                model=main_mod.model_name,
                lang=lang,
            )
        else:
            await message.answer(
                tr(lang, "multimodal_not_supported", modality=tr(lang, "modality_stt"))
            )
            return

    if transcript.startswith("[!]"):
        await message.answer(f"{transcript}")
        return

    await message.answer(tr(lang, "transcription_label") + " " + transcript, parse_mode="HTML")
    await asyncio.sleep(0.3)

    #  Phase 2: Vibe model responds (main provider's vibe context)
    await message.bot.send_chat_action(message.chat.id, "typing")
    history = await load_history(session, vibe_sesh.id)
    main_chat = await get_main_chat_model(session, user.id)
    if main_chat:
        main_provider, main_model = main_chat
        stream_gen = send_message_stream(main_provider, history, transcript, model=main_model, lang=lang)
        reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user), save_reasoning=is_savereasoning_enabled(user), lang=user.language or "ru")
    else:
        stream_gen = send_message_stream(None, history, transcript, lang=lang)
        reply, _ = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user), save_reasoning=is_savereasoning_enabled(user), lang=user.language or "ru")

    await save_history(session, vibe_sesh.id, f"[Голосовое] {transcript}", reply)
