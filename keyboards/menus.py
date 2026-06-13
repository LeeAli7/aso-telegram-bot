from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
)
from services.translations import tr

_file_id_map: dict[int, str] = {}
_file_id_counter = 0


def _register_file_id(fname: str) -> int:
    global _file_id_counter
    _file_id_counter += 1
    fid = _file_id_counter
    _file_id_map[fid] = fname
    return fid


def resolve_file_id(fid: int) -> str | None:
    return _file_id_map.get(fid)


def _cleanup_old_ids():
    if len(_file_id_map) > 500:
        _file_id_map.clear()


_FILE_ICONS = {
    ".py": "🐍", ".sh": "💻", ".json": "📋", ".md": "📝",
    ".txt": "📄", ".yaml": "📋", ".yml": "📋", ".toml": "⚙️",
    ".cfg": "⚙️", ".ini": "⚙️", ".html": "🌐", ".css": "🎨",
    ".js": "📜", ".ts": "📜", ".jsx": "⚛️", ".tsx": "⚛️",
    ".go": "🔵", ".rs": "🦀", ".java": "☕", ".c": "⚙️", ".cpp": "⚙️",
    ".h": "📋", ".sql": "🗄", ".xml": "📋", ".php": "🐘", ".rb": "💎",
    ".swift": "🕊", ".dockerfile": "🐳", ".env": "🔒",
    ".png": "🖼️", ".jpg": "🖼️", ".jpeg": "🖼️", ".gif": "🎞️",
    ".svg": "🖼️", ".webp": "🖼️", ".ico": "🖼️",
    ".mp3": "🎵", ".wav": "🎵", ".ogg": "🎵", ".mp4": "🎬",
    ".zip": "📦", ".tar": "📦", ".gz": "📦",
}


def _icon_for(filename: str) -> str:
    name = filename.lower()
    for ext, icon in _FILE_ICONS.items():
        if name.endswith(ext):
            return icon
    return "📄"


def main_menu(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(lang, "main_chat")),
                KeyboardButton(text=tr(lang, "main_settings")),
            ],
            [
                KeyboardButton(text=tr(lang, "main_vibe")),
                KeyboardButton(text=tr(lang, "main_help")),
            ],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def settings_menu(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(lang, "settings_providers")),
                KeyboardButton(text=tr(lang, "settings_language")),
            ],
            [
                KeyboardButton(text=tr(lang, "settings_multimodal")),
            ],
            [KeyboardButton(text=tr(lang, "back"))],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def multimodal_menu(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(lang, "multimodal_vision")),
                KeyboardButton(text=tr(lang, "multimodal_stt")),
            ],
            [
                KeyboardButton(text=tr(lang, "multimodal_tts")),
                KeyboardButton(text=tr(lang, "multimodal_documents")),
            ],
            [KeyboardButton(text=tr(lang, "back"))],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def multimodal_modality_inline(providers: list, modality: str, current_provider_id: int | None, lang: str = "ru") -> InlineKeyboardMarkup:
    """Инлайн-кнопки для выбора провайдера под модальность."""
    from database.models import Provider
    kb = []
    for p in providers:
        prefix = "🟢 " if p.id == current_provider_id else ""
        label = f"{prefix}{p.name}"
        kb.append([InlineKeyboardButton(text=label, callback_data=f"mm_set:{modality}:{p.id}")])
    if current_provider_id:
        kb.append([InlineKeyboardButton(text=tr(lang, "multimodal_reset"), callback_data=f"mm_reset:{modality}")])
    kb.append([InlineKeyboardButton(text=tr(lang, "providers_back"), callback_data=f"mm_back")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


# ═══════════════════════════════════════════
# Клавиатуры управления моделями
# ═══════════════════════════════════════════


def models_list_inline(models: list, provider_id: int, lang: str = "ru") -> InlineKeyboardMarkup:
    """Список моделей провайдера (inline)."""
    from database.models import Model as _Model
    kb = []
    for m in models:
        prefix = "🟢 " if m.is_default else ""
        label = f"{prefix}{m.model_name}"
        if m.is_default:
            label += f" ({tr(lang, 'models_default_label')})"
        caps = []
        if m.supports_vision:
            caps.append("📷")
        if m.supports_stt:
            caps.append("🎤STT")
        if m.supports_tts:
            caps.append("🔊TTS")
        if m.supports_documents:
            caps.append("📄")
        if caps:
            label += " " + " ".join(caps)
        kb.append([InlineKeyboardButton(text=label, callback_data=f"model_action:{m.id}:info")])
    kb.append([InlineKeyboardButton(text=tr(lang, "models_add"), callback_data=f"model_add:{provider_id}")])
    kb.append([InlineKeyboardButton(text=tr(lang, "back"), callback_data=f"models_back_providers:{provider_id}")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def model_actions_inline(model, lang: str = "ru") -> InlineKeyboardMarkup:
    """Действия над одной моделью."""
    default_text = tr(lang, "models_set_default")
    if model.is_default:
        default_text = f"🟢 {tr(lang, 'models_default_label')}"
    kb = [
        [InlineKeyboardButton(text=default_text, callback_data=f"model_action:{model.id}:set_default")],
        [InlineKeyboardButton(text=tr(lang, "models_caps"), callback_data=f"model_action:{model.id}:caps")],
        [InlineKeyboardButton(text=tr(lang, "models_delete"), callback_data=f"model_action:{model.id}:delete")],
        [InlineKeyboardButton(text=tr(lang, "back"), callback_data=f"models_list:{model.provider_id}")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


def model_capabilities_inline(model, lang: str = "ru") -> InlineKeyboardMarkup:
    """Переключатели возможностей модели."""
    def cap_btn(label: str, field: str, enabled: bool):
        text = f"{'✅' if enabled else '⚪'} {label}"
        return InlineKeyboardButton(text=text, callback_data=f"model_cap:{model.id}:{field}")

    from database.models import Model as _Model
    kb = [
        [cap_btn("📷 " + tr(lang, "modality_vision"), "vision", model.supports_vision)],
        [cap_btn("🎤 " + tr(lang, "modality_stt"), "stt", model.supports_stt)],
        [cap_btn("🔊 " + tr(lang, "modality_tts"), "tts", model.supports_tts)],
        [cap_btn("📄 " + tr(lang, "modality_documents"), "documents", model.supports_documents)],
        [InlineKeyboardButton(text=tr(lang, "back"), callback_data=f"model_action:{model.id}:info")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


def chat_models_switch_inline(models: list, provider_id: int, lang: str = "ru") -> InlineKeyboardMarkup:
    """Список моделей для переключения в чате (без кнопки Добавить, с Назад в чат)."""
    kb = []
    for m in models:
        prefix = "🟢 " if m.is_default else "⚪ "
        label = f"{prefix}{m.model_name}"
        if m.is_default:
            label += f" ({tr(lang, 'models_default_label')})"
        kb.append([InlineKeyboardButton(text=label, callback_data=f"chat_switch_model:{m.id}")])
    kb.append([InlineKeyboardButton(text=tr(lang, "back"), callback_data="chat_back_from_models")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def providers_menu(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(lang, "providers_add")),
                KeyboardButton(text=tr(lang, "providers_my")),
            ],
            [
                KeyboardButton(text=tr(lang, "providers_switch")),
                KeyboardButton(text=tr(lang, "back")),
            ],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def back_menu(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=tr(lang, "back"))]],
        resize_keyboard=True,
        persistent=True,
    )


def cancel_menu(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=tr(lang, "cancel"))]],
        resize_keyboard=True,
        persistent=True,
    )


def providers_list_inline(providers: list, action: str, lang: str = "ru") -> InlineKeyboardMarkup:
    buttons = []
    for p in providers:
        active_mark = "✅ " if p.is_active else ""
        buttons.append([
            InlineKeyboardButton(
                text=f"{active_mark}{p.name}",
                callback_data=f"{action}:{p.id}",
            )
        ])
    buttons.append([
        InlineKeyboardButton(text=tr(lang, "providers_back"), callback_data="providers_back"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def provider_actions_inline(provider_id: int, lang: str = "ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=tr(lang, "providers_activate"), callback_data=f"switch:{provider_id}"),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "providers_edit_btn"), callback_data=f"edit:{provider_id}"),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "models_list"), callback_data=f"models_list:{provider_id}"),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "providers_delete_btn"), callback_data=f"delete:{provider_id}"),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "providers_back"), callback_data="providers_back"),
            ],
        ]
    )


def edit_provider_menu(provider_id: int, lang: str = "ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=tr(lang, "providers_edit_name"), callback_data=f"edit_name:{provider_id}"),
                InlineKeyboardButton(text=tr(lang, "providers_edit_base_url"), callback_data=f"edit_url:{provider_id}"),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "providers_edit_api_key"), callback_data=f"edit_key:{provider_id}"),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "providers_back"), callback_data=f"manage:{provider_id}"),
            ],
        ]
    )


def confirm_delete_inline(provider_id: int, lang: str = "ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=tr(lang, "providers_delete_yes"), callback_data=f"confirm_delete:{provider_id}"),
                InlineKeyboardButton(text=tr(lang, "providers_delete_cancel"), callback_data=f"manage:{provider_id}"),
            ],
        ]
    )


def edit_back_menu(provider_id: int, lang: str = "ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "providers_back"), callback_data=f"manage:{provider_id}")],
        ]
    )



def vibe_menu(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(lang, "vibe_new_project")),
                KeyboardButton(text=tr(lang, "vibe_my_projects")),
            ],
            [KeyboardButton(text=tr(lang, "back"))],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def vibe_coding_menu(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(lang, "vibe_files")),
                KeyboardButton(text=tr(lang, "vibe_tree")),
            ],
            [
                KeyboardButton(text=tr(lang, "vibe_run")),
                KeyboardButton(text=tr(lang, "vibe_terminal")),
            ],
            [KeyboardButton(text=tr(lang, "vibe_download"))],
            [KeyboardButton(text=tr(lang, "vibe_delete_project"))],
            [KeyboardButton(text=tr(lang, "vibe_exit"))],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def projects_list_inline(projects: list, lang: str = "ru") -> InlineKeyboardMarkup:
    buttons = []
    for p in projects:
        buttons.append([
            InlineKeyboardButton(text=p.name, callback_data=f"vibe_open:{p.id}"),
        ])
    if not buttons:
        buttons.append([
            InlineKeyboardButton(text="(нет проектов)", callback_data="vibe_noop"),
        ])
    buttons.append([
        InlineKeyboardButton(text=tr(lang, "back"), callback_data="vibe_menu_back"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def project_actions_inline(project_id: int, lang: str = "ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Открыть (вайб)", callback_data=f"vibe_start:{project_id}"),
            ],
            [
                InlineKeyboardButton(text="Скачать zip", callback_data=f"vibe_zip:{project_id}"),
            ],
            [
                InlineKeyboardButton(text="❌ Удалить проект", callback_data=f"vibe_delete:{project_id}"),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "back"), callback_data="vibe_list"),
            ],
        ]
    )


def confirm_delete_project_inline(project_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"vibe_confirm_delete:{project_id}"),
                InlineKeyboardButton(text="❌ Отмена", callback_data=f"vibe_open:{project_id}"),
            ],
        ]
    )


def vibe_files_inline(files: list[str], lang: str = "ru") -> InlineKeyboardMarkup:
    _cleanup_old_ids()
    buttons = []
    for fname in sorted(files):
        fid = _register_file_id(fname)
        icon = _icon_for(fname)
        buttons.append([
            InlineKeyboardButton(
                text=f"{icon} {fname}",
                callback_data=f"vfb:{fid}",
            )
        ])
    if not buttons:
        buttons.append([
            InlineKeyboardButton(text="(нет файлов)", callback_data="vibe_noop"),
        ])
    buttons.append([
        InlineKeyboardButton(text=tr(lang, "back"), callback_data="vibe_back_to_project"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def file_actions_inline(fname: str) -> InlineKeyboardMarkup:
    fid = _register_file_id(fname)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Смотреть код", callback_data=f"vfb:{fid}:view"),
                InlineKeyboardButton(text="Скачать", callback_data=f"vfb:{fid}:download"),
            ],
            [InlineKeyboardButton(text="🗑 Удалить", callback_data=f"vfb:{fid}:delete_prompt")],
            [InlineKeyboardButton(text="К списку файлов", callback_data="vibe_files_list")],
        ]
    )


def confirm_delete_file_inline(fname: str) -> InlineKeyboardMarkup:
    fid = _register_file_id(fname)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"vfb:{fid}:confirm_delete"),
                InlineKeyboardButton(text="❌ Отмена", callback_data=f"vfb:{fid}:view"),
            ],
        ]
    )


def vibe_run_inline(py_files: list[str]) -> InlineKeyboardMarkup:
    buttons = []
    for fname in sorted(py_files):
        fid = _register_file_id(fname)
        buttons.append([
            InlineKeyboardButton(text=fname, callback_data=f"vfb:{fid}:run"),
        ])
    buttons.append([
        InlineKeyboardButton(text="Своя команда", callback_data="vibe_terminal_start"),
    ])
    buttons.append([
        InlineKeyboardButton(text="❌ Отмена", callback_data="vibe_noop"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def vibe_stop_run_inline() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Остановить", callback_data="vibe_stop_process")],
        ]
    )


def terminal_menu(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(lang, "vibe_tree")),
                KeyboardButton(text=tr(lang, "vibe_active")),
            ],
            [KeyboardButton(text=tr(lang, "terminal_exit"))],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def interactive_menu(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(lang, "interactive_enter")),
                KeyboardButton(text=tr(lang, "interactive_ctrlc")),
            ],
            [
                KeyboardButton(text=tr(lang, "vibe_active")),
                KeyboardButton(text=tr(lang, "interactive_stop")),
            ],
            [KeyboardButton(text=tr(lang, "interactive_exit"))],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def compare_menu(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(lang, "compare_exit")),
                KeyboardButton(text=tr(lang, "compare_switch")),
            ],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def chat_menu(lang: str = "ru") -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(lang, "chat_clear")),
                KeyboardButton(text=tr(lang, "chat_sessions")),
                KeyboardButton(text=tr(lang, "chat_new")),
            ],
            [
                KeyboardButton(text=tr(lang, "chat_compare")),
                KeyboardButton(text=tr(lang, "chat_switch_provider")),
                KeyboardButton(text=tr(lang, "chat_home")),
            ],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def sessions_list_inline(sessions: list, page: int, total_pages: int) -> InlineKeyboardMarkup:
    buttons = []
    for s in sessions:
        active_mark = "🟠 " if s.is_active else ""
        buttons.append([
            InlineKeyboardButton(
                text=f"{active_mark}{s.name}",
                callback_data=f"session_select:{s.id}"
            ),
            InlineKeyboardButton(
                text="✏️",
                callback_data=f"session_rename:{s.id}"
            ),
            InlineKeyboardButton(
                text="🗑",
                callback_data=f"session_delete:{s.id}"
            ),
        ])
    # пагинация
    nav_row = []
    if page > 0:
        nav_row.append(
            InlineKeyboardButton(text="◀️", callback_data=f"session_page:{page - 1}")
        )
    nav_row.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="session_noop"))
    if page < total_pages - 1:
        nav_row.append(
            InlineKeyboardButton(text="▶️", callback_data=f"session_page:{page + 1}")
        )
    if nav_row:
        buttons.append(nav_row)
    buttons.append([
        InlineKeyboardButton(text="➕ Session", callback_data="session_create"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def language_inline(current: str) -> InlineKeyboardMarkup:
    ru_check = " ✅" if current == "ru" else ""
    en_check = " ✅" if current == "en" else ""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"🇷🇺 Русский{ru_check}", callback_data="lang_set:ru")],
            [InlineKeyboardButton(text=f"🇬🇧 English{en_check}", callback_data="lang_set:en")],
        ]
    )
