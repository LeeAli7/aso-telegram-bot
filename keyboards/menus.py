from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
)
from services.translations import tr

_file_id_map: dict[int, str] = {}
_file_id_counter = 0


# ─── Modality capability filter ────────────────────────────────
_MODALITY_CAP_MAP = {
    "photo": "supports_vision",
    "video": "supports_vision",
    "stt": "supports_stt",
    "tts": "supports_tts",
    "web_search": "supports_web_search",
}


def _model_supports_modality(m, modality: str) -> bool:
    """Check if model has the capability flag for the given modality."""
    field = _MODALITY_CAP_MAP.get(modality)
    if field:
        return bool(getattr(m, field, False))
    return True  # unknown modality — show anyway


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


def language_menu(lang: str = "ru", show_back: bool = True) -> ReplyKeyboardMarkup:
    """Language selection as ReplyKeyboard with flags."""
    kb = [
        [KeyboardButton(text="Русский")],
        [KeyboardButton(text="English")],
    ]
    if show_back:
        kb.append([KeyboardButton(text=tr(lang, "back_to_settings"))])
    return ReplyKeyboardMarkup(
        keyboard=kb,
        resize_keyboard=True,
        persistent=True,
    )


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
                KeyboardButton(text=tr(lang, "multimodal_video")),
            ],
            [
                KeyboardButton(text=tr(lang, "multimodal_stt")),
                KeyboardButton(text=tr(lang, "multimodal_tts")),
            ],
            [
                KeyboardButton(text=tr(lang, "multimodal_web_search")),
            ],
            [KeyboardButton(text=tr(lang, "back"))],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def multimodal_choice_inline(lang: str = "ru") -> InlineKeyboardMarkup:
    """Inline choice of modality (replaces reply keyboard multimodal_menu)."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=tr(lang, "multimodal_vision"), callback_data="mm_choice:photo"),
                InlineKeyboardButton(text=tr(lang, "multimodal_video"), callback_data="mm_choice:video"),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "multimodal_stt"), callback_data="mm_choice:stt"),
                InlineKeyboardButton(text=tr(lang, "multimodal_tts"), callback_data="mm_choice:tts"),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "multimodal_web_search"), callback_data="mm_choice:web_search"),
            ],
            [InlineKeyboardButton(text=tr(lang, "back"), callback_data="mm_choice_back")],
        ]
    )


def multimodal_choice_menu(lang: str = "ru") -> ReplyKeyboardMarkup:
    """Modality type selection as ReplyKeyboard."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(lang, "multimodal_vision")),
                KeyboardButton(text=tr(lang, "multimodal_video")),
            ],
            [
                KeyboardButton(text=tr(lang, "multimodal_stt")),
                KeyboardButton(text=tr(lang, "multimodal_tts")),
            ],
            [
                KeyboardButton(text=tr(lang, "multimodal_web_search")),
            ],
            [KeyboardButton(text=tr(lang, "back"))],
        ],
        resize_keyboard=True,
    )




def multimodal_modality_inline(providers: list, modality: str, current_model_id: int | None, lang: str = "ru") -> InlineKeyboardMarkup:
    """Inline provider selection for a modality."""
    kb = []
    has_active = False
    for p in providers:
        # Count only models that support this modality
        relevant = [m for m in (p.models or []) if _model_supports_modality(m, modality)]
        model_count = len(relevant)
        is_active = any(m.id == current_model_id for m in relevant)
        if is_active:
            has_active = True
        prefix = "• " if is_active else ""
        label = f"{prefix}{p.name} ({model_count} мод.)" if model_count else f"{prefix}{p.name}"
        kb.append([InlineKeyboardButton(text=label, callback_data=f"mm_show_models:{modality}:{p.id}")])
    if has_active:
        kb.append([InlineKeyboardButton(text=tr(lang, "multimodal_reset"), callback_data=f"mm_reset:{modality}")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def multimodal_models_inline(models: list, modality: str, provider_id: int, current_model_id: int | None, lang: str = "ru") -> InlineKeyboardMarkup:
    """Model list for choosing under a modality. Filters by capability."""
    kb = []
    for m in models:
        if not _model_supports_modality(m, modality):
            continue
        prefix = "• " if m.id == current_model_id else ""
        label = f"{prefix}{m.display_name}"
        caps = []
        if m.supports_vision:
            caps.append("V")
        if m.supports_stt:
            caps.append("S")
        if m.supports_tts:
            caps.append("T")
        if m.supports_documents:
            caps.append("D")
        if m.supports_web_search:
            caps.append("W")
        if caps:
            label += " [" + " ".join(caps) + "]"
        kb.append([InlineKeyboardButton(text=label, callback_data=f"mm_set_model:{modality}:{m.id}")])
    kb.append([InlineKeyboardButton(text=f"{tr(lang, 'back')}", callback_data=f"mm_back_to_providers:{modality}")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def mm_provider_actions(lang: str = "ru") -> ReplyKeyboardMarkup:
    """ReplyKeyboard when viewing providers: Add provider + Back."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=tr(lang, "providers_add"))],
            [KeyboardButton(text=tr(lang, "mm_back_to_modalities"))],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def mm_model_actions(lang: str = "ru") -> ReplyKeyboardMarkup:
    """ReplyKeyboard when viewing models: Add model + Back."""
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=tr(lang, "models_add"))],
            [KeyboardButton(text=tr(lang, "mm_back_to_providers"))],
        ],
        resize_keyboard=True,
        persistent=True,
    )


# (mm_model_actions removed — replaced by direct model name input)


# ---------------------------------------------------------------
# Model management keyboards
# ---------------------------------------------------------------


def models_list_inline(models: list, provider_id: int, lang: str = "ru", is_system: bool = False, active_model_id: int | None = None) -> InlineKeyboardMarkup:
    """Provider model list (inline). Filters out multimodal-only models (context_length=0)."""
    kb = []
    for m in models:
        # Skip multimodal-only models (added via multimodal settings)
        if m.context_length == 0 and not m.is_default:
            continue
        is_active = m.id == active_model_id
        prefix = "* " if is_active else ""
        label = f"{prefix}{m.display_name}"
        if is_active:
            label += f" ({tr(lang, 'models_default_label')})"
        caps = []
        if m.supports_vision:
            caps.append("V")
        if m.supports_stt:
            caps.append("S")
        if m.supports_tts:
            caps.append("T")
        if m.supports_documents:
            caps.append("D")
        if m.supports_web_search:
            caps.append("W")
        if caps:
            label += " [" + " ".join(caps) + "]"
        kb.append([InlineKeyboardButton(text=label, callback_data=f"model_action:{m.id}:info")])
    if not is_system:
        kb.append([InlineKeyboardButton(text=tr(lang, "models_add"), callback_data=f"model_add:{provider_id}")])
    kb.append([InlineKeyboardButton(text=tr(lang, "back"), callback_data=f"models_back_providers:{provider_id}")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def model_actions_inline(model, lang: str = "ru") -> InlineKeyboardMarkup:
    """Single model actions."""
    default_text = tr(lang, "models_set_default")
    if model.is_default:
        default_text = f"* {tr(lang, 'models_default_label')}"
    kb = [
        [InlineKeyboardButton(text=default_text, callback_data=f"model_action:{model.id}:set_default")],
        [InlineKeyboardButton(text=tr(lang, "models_caps"), callback_data=f"model_action:{model.id}:caps")],
        [InlineKeyboardButton(text=tr(lang, "models_edit"), callback_data=f"model_action:{model.id}:edit")],
        [InlineKeyboardButton(text=tr(lang, "models_delete"), callback_data=f"model_action:{model.id}:delete")],
        [InlineKeyboardButton(text=tr(lang, "back"), callback_data=f"models_list:{model.provider_id}")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


def model_edit_inline(model, lang: str = "ru") -> InlineKeyboardMarkup:
    """Model editing options (separate from main actions)."""
    kb = [
        [InlineKeyboardButton(text=tr(lang, "models_field_temperature"), callback_data=f"model_action:{model.id}:edit_temp")],
        [InlineKeyboardButton(text=tr(lang, "models_field_context"), callback_data=f"model_action:{model.id}:edit_ctx")],
        [InlineKeyboardButton(text=tr(lang, "models_field_prompt"), callback_data=f"model_action:{model.id}:edit_prompt")],
        [InlineKeyboardButton(text=tr(lang, "back"), callback_data=f"model_action:{model.id}:info")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


def model_capabilities_inline(model, lang: str = "ru") -> InlineKeyboardMarkup:
    """Model capability toggles."""
    def cap_btn(label: str, field: str, enabled: bool):
        text = f"{'' if enabled else ''} {label}"
        return InlineKeyboardButton(text=text, callback_data=f"model_cap:{model.id}:{field}")

    kb = [
        [cap_btn(tr(lang, "modality_vision"), "vision", model.supports_vision)],
        [cap_btn(tr(lang, "modality_stt"), "stt", model.supports_stt)],
        [cap_btn(tr(lang, "modality_tts"), "tts", model.supports_tts)],
        [cap_btn(tr(lang, "modality_documents"), "documents", model.supports_documents)],
        [cap_btn(tr(lang, "modality_web_search"), "web_search", model.supports_web_search)],
        [InlineKeyboardButton(text=tr(lang, "back"), callback_data=f"model_action:{model.id}:info")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


def chat_models_switch_inline(models: list, provider_id: int, lang: str = "ru", active_model_id: int | None = None) -> InlineKeyboardMarkup:
    """Model list for switching in chat. Filters out multimodal-only models."""
    kb = []
    for m in models:
        if m.context_length == 0 and not m.is_default:
            continue
        is_active = m.id == active_model_id
        prefix = "* " if is_active else ""
        label = f"{prefix}{m.display_name}"
        if is_active:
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
    # Точка на системном провайдере — только если у юзера нет своего активного
    has_user_active = any(not p.is_system and p.is_active for p in providers)
    for p in providers:
        show_active = p.is_active and (not p.is_system or not has_user_active)
        active_mark = "• " if show_active else ""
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


def provider_actions_inline(provider_id: int, lang: str = "ru", is_system: bool = False) -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(text=tr(lang, "providers_activate"), callback_data=f"switch:{provider_id}")],
    ]
    if not is_system:
        buttons.append([InlineKeyboardButton(text=tr(lang, "providers_edit_btn"), callback_data=f"edit:{provider_id}")])
    buttons.append([InlineKeyboardButton(text=tr(lang, "models_list"), callback_data=f"models_list:{provider_id}")])
    if not is_system:
        buttons.append([InlineKeyboardButton(text=tr(lang, "providers_delete_btn"), callback_data=f"delete:{provider_id}")])
    buttons.append([InlineKeyboardButton(text=tr(lang, "providers_back"), callback_data="providers_back")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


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


def edit_back_menu(provider_id: int, lang: str = "ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "providers_back"), callback_data=f"manage:{provider_id}")]
        ]
    )


def confirm_delete_inline(provider_id: int, lang: str = "ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=tr(lang, "providers_delete_yes"), callback_data=f"confirm_delete:{provider_id}"),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "cancel"), callback_data=f"manage:{provider_id}"),
            ],
        ]
    )


# ---------------------------------------------------------------
# Session keyboards
# ---------------------------------------------------------------


def sessions_list_inline(sessions: list, active_id: int | None, page: int = 1, total_pages: int = 1, lang: str = "ru") -> InlineKeyboardMarkup:
    kb = []
    for s in sessions:
        active_mark = "• " if s.id == active_id else ""
        display_name = s.name or str(s.id)
        if display_name == "Новый чат":
            display_name = tr(lang, "session_name_default")
        kb.append([
            InlineKeyboardButton(text=f"{active_mark}{display_name}", callback_data=f"session_switch:{s.id}:{page}"),
            InlineKeyboardButton(text="", callback_data=f"session_rename:{s.id}"),
            InlineKeyboardButton(text="", callback_data=f"session_delete:{s.id}"),
        ])
    # Пагинация
    nav_row = []
    if page > 1:
        nav_row.append(InlineKeyboardButton(text="", callback_data=f"session_page:{page - 1}"))
    nav_row.append(InlineKeyboardButton(text=f"{page}/{total_pages}", callback_data="session_noop"))
    if page < total_pages:
        nav_row.append(InlineKeyboardButton(text="", callback_data=f"session_page:{page + 1}"))
    if nav_row:
        kb.append(nav_row)
    # Нижняя строка: новая сессия, назад
    kb.append([
        InlineKeyboardButton(text=f" {tr(lang, 'session_new').strip()}", callback_data="session_new"),
        InlineKeyboardButton(text=f" {tr(lang, 'back').strip()}", callback_data="session_back"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def session_delete_confirm_inline(session_id: int, page: int, lang: str = "ru") -> InlineKeyboardMarkup:
    """Инлайн-клавиатура подтверждения удаления сессии."""
    kb = [
        [InlineKeyboardButton(text=f" {tr(lang, 'session_delete_yes')}", callback_data=f"session_confirm_delete:yes:{session_id}:{page}")],
        [InlineKeyboardButton(text=f" {tr(lang, 'session_delete_no')}", callback_data=f"session_confirm_delete:no:{session_id}:{page}")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


def session_actions_inline(session_id: int, is_active: bool, lang: str = "ru") -> InlineKeyboardMarkup:
    kb = [
        [InlineKeyboardButton(text=tr(lang, "session_rename"), callback_data=f"session_rename:{session_id}")],
        [InlineKeyboardButton(text=tr(lang, "session_delete"), callback_data=f"session_delete:{session_id}")],
    ]
    if not is_active:
        kb.insert(0, [InlineKeyboardButton(text=tr(lang, "session_switch"), callback_data=f"session_switch:{session_id}")])
    kb.append([InlineKeyboardButton(text=tr(lang, "back"), callback_data="session_list")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


# ---------------------------------------------------------------
# Language
# ---------------------------------------------------------------


def language_inline(current: str = "ru") -> InlineKeyboardMarkup:
    ru_active = current == "ru"
    en_active = current == "en"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"{'• ' if ru_active else ''}Русский", callback_data="lang_set:ru")],
            [InlineKeyboardButton(text=f"{'• ' if en_active else ''}English", callback_data="lang_set:en")],
        ]
    )


# ---------------------------------------------------------------
# Compare mode
# ---------------------------------------------------------------


def compare_providers_inline(providers: list, selected_ids: set[int], lang: str = "ru") -> InlineKeyboardMarkup:
    kb = []
    for p in providers:
        mark = "• " if p.id in selected_ids else ""
        label = f"{mark}{p.name}"
        if p.id in selected_ids:
            callback = f"comp_unselect:{p.id}"
        else:
            callback = f"comp_select:{p.id}"
        kb.append([InlineKeyboardButton(text=label, callback_data=callback)])
    kb.append([InlineKeyboardButton(text=tr(lang, "compare_go"), callback_data="comp_go")])
    kb.append([InlineKeyboardButton(text=tr(lang, "cancel"), callback_data="comp_cancel")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def compare_models_inline(models: list, provider_id: int, lang: str = "ru") -> InlineKeyboardMarkup:
    kb = []
    for m in models:
        label = m.display_name
        if m.is_default:
            label += f" ({tr(lang, 'models_default_label')})"
        kb.append([InlineKeyboardButton(text=label, callback_data=f"comp_model:{provider_id}:{m.id}")])
    kb.append([InlineKeyboardButton(text=tr(lang, "back"), callback_data="comp_back_providers")])
    return InlineKeyboardMarkup(inline_keyboard=kb)


def compare_active_inline(lang: str = "ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "compare_abort"), callback_data="comp_abort")],
            [InlineKeyboardButton(text=tr(lang, "compare_exit"), callback_data="comp_exit")],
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
                InlineKeyboardButton(text=tr(lang, "vibe_open_project"), callback_data=f"vibe_start:{project_id}"),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "vibe_download_zip"), callback_data=f"vibe_zip:{project_id}"),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "vibe_delete_project"), callback_data=f"vibe_delete:{project_id}"),
            ],
            [
                InlineKeyboardButton(text=tr(lang, "back"), callback_data="vibe_list"),
            ],
        ]
    )


def confirm_delete_project_inline(project_id: int, lang: str = "ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=tr(lang, "vibe_confirm_delete_btn"), callback_data=f"vibe_confirm_delete:{project_id}"),
                InlineKeyboardButton(text=tr(lang, "cancel"), callback_data=f"vibe_open:{project_id}"),
            ],
        ]
    )


def vibe_files_inline(files: list[str], lang: str = "ru") -> InlineKeyboardMarkup:
    _cleanup_old_ids()
    buttons = []
    for fname in sorted(files):
        fid = _register_file_id(fname)
        buttons.append([
            InlineKeyboardButton(
                text=fname,
                callback_data=f"vfb:{fid}",
            )
        ])
    if not buttons:
        buttons.append([
            InlineKeyboardButton(text=tr(lang, "vibe_no_files_yet"), callback_data="vibe_noop"),
        ])
    buttons.append([
        InlineKeyboardButton(text=tr(lang, "back"), callback_data="vibe_back_to_project"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def file_actions_inline(fname: str, lang: str = "ru") -> InlineKeyboardMarkup:
    fid = _register_file_id(fname)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=tr(lang, "vibe_file_actions_view"), callback_data=f"vfb:{fid}:preview"),
                InlineKeyboardButton(text=tr(lang, "vibe_file_actions_download"), callback_data=f"vfb:{fid}:download"),
            ],
            [InlineKeyboardButton(text=tr(lang, "vibe_file_actions_delete"), callback_data=f"vfb:{fid}:delete_prompt")],
            [InlineKeyboardButton(text=tr(lang, "vibe_file_actions_list"), callback_data="vibe_files_list")],
        ]
    )


def confirm_delete_file_inline(fname: str, lang: str = "ru") -> InlineKeyboardMarkup:
    fid = _register_file_id(fname)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=tr(lang, "vibe_file_actions_confirm_delete"), callback_data=f"vfb:{fid}:confirm_delete"),
                InlineKeyboardButton(text=tr(lang, "cancel"), callback_data=f"vfb:{fid}:view"),
            ],
        ]
    )


def vibe_run_inline(py_files: list[str], lang: str = "ru") -> InlineKeyboardMarkup:
    buttons = []
    for fname in sorted(py_files):
        fid = _register_file_id(fname)
        buttons.append([
            InlineKeyboardButton(text=fname, callback_data=f"vfb:{fid}:run"),
        ])
    buttons.append([
        InlineKeyboardButton(text=tr(lang, "vibe_run_own_command"), callback_data="vibe_terminal_start"),
    ])
    buttons.append([
        InlineKeyboardButton(text=tr(lang, "cancel"), callback_data="vibe_noop"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def vibe_stop_run_inline(lang: str = "ru") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "vibe_stop"), callback_data="vibe_stop_process")],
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
            [KeyboardButton(text=tr(lang, "interactive_enter"))],
            [
                KeyboardButton(text=tr(lang, "vibe_active")),
                KeyboardButton(text=tr(lang, "interactive_stop")),
            ],
            [KeyboardButton(text=tr(lang, "interactive_exit"))],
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
