from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
)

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


def main_menu() -> ReplyKeyboardMarkup:
    buttons = [
        [
            KeyboardButton(text="💬 Чат"),
            KeyboardButton(text="⚙️ Провайдеры"),
        ],
        [
            KeyboardButton(text="🖥️ Вайбкодинг"),
            KeyboardButton(text="📖 Помощь"),
        ],
    ]
    return ReplyKeyboardMarkup(
        keyboard=buttons,
        resize_keyboard=True,
        persistent=True,
    )


def providers_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="➕ Добавить провайдера"),
                KeyboardButton(text="📋 Мои провайдеры"),
            ],
            [
                KeyboardButton(text="🔄 Переключить провайдера"),
                KeyboardButton(text="🔙 Назад"),
            ],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def back_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="🔙 Назад")]],
        resize_keyboard=True,
        persistent=True,
    )


def cancel_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Отмена")]],
        resize_keyboard=True,
        persistent=True,
    )


def providers_list_inline(providers: list, action: str) -> InlineKeyboardMarkup:
    buttons = []
    for p in providers:
        active_mark = "✅ " if p.is_active else ""
        buttons.append([
            InlineKeyboardButton(
                text=f"{active_mark}{p.name} ({p.model})",
                callback_data=f"{action}:{p.id}",
            )
        ])
    buttons.append([
        InlineKeyboardButton(text="🔙 Назад", callback_data="providers_back"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def provider_actions_inline(provider_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔄 Сделать активным", callback_data=f"switch:{provider_id}"),
            ],
            [
                InlineKeyboardButton(text="✏️ Редактировать", callback_data=f"edit:{provider_id}"),
            ],
            [
                InlineKeyboardButton(text="❌ Удалить", callback_data=f"delete:{provider_id}"),
                InlineKeyboardButton(text="🗑 Очистить историю", callback_data=f"clear_history:{provider_id}"),
            ],
            [
                InlineKeyboardButton(text="🔙 К списку", callback_data="providers_back"),
            ],
        ]
    )


def edit_provider_menu(provider_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📝 Название", callback_data=f"edit_name:{provider_id}"),
                InlineKeyboardButton(text="🧠 Модель", callback_data=f"edit_model:{provider_id}"),
            ],
            [
                InlineKeyboardButton(text="🔗 Base URL", callback_data=f"edit_url:{provider_id}"),
                InlineKeyboardButton(text="🔑 API Key", callback_data=f"edit_key:{provider_id}"),
            ],
            [
                InlineKeyboardButton(text="💬 Системный промпт", callback_data=f"edit_prompt:{provider_id}"),
            ],
            [
                InlineKeyboardButton(text="🌡 Температура", callback_data=f"edit_temp:{provider_id}"),
                InlineKeyboardButton(text="💾 Контекст", callback_data=f"edit_ctx:{provider_id}"),
            ],
            [
                InlineKeyboardButton(text="🔙 Назад", callback_data=f"manage:{provider_id}"),
            ],
        ]
    )


def confirm_delete_inline(provider_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"confirm_delete:{provider_id}"),
                InlineKeyboardButton(text="❌ Отмена", callback_data=f"manage:{provider_id}"),
            ],
        ]
    )


def edit_back_menu(provider_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data=f"manage:{provider_id}")],
        ]
    )


def vibe_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="➕ Новый проект"),
                KeyboardButton(text="📂 Мои проекты"),
            ],
            [KeyboardButton(text="🔙 Назад")],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def vibe_coding_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="📂 Файлы"),
                KeyboardButton(text="📁 Дерево файлов"),
            ],
            [
                KeyboardButton(text="▶️ Запустить"),
                KeyboardButton(text="💻 Терминал"),
            ],
            [KeyboardButton(text="📤 Скачать проект")],
            [KeyboardButton(text="🗑️ Удалить проект")],
            [KeyboardButton(text="🚪 Выйти из режима")],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def projects_list_inline(projects: list) -> InlineKeyboardMarkup:
    buttons = []
    for p in projects:
        buttons.append([
            InlineKeyboardButton(text=f"📁 {p.name}", callback_data=f"vibe_open:{p.id}"),
        ])
    if not buttons:
        buttons.append([
            InlineKeyboardButton(text="(нет проектов)", callback_data="vibe_noop"),
        ])
    buttons.append([
        InlineKeyboardButton(text="🔙 Назад", callback_data="vibe_menu_back"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def project_actions_inline(project_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🖥️ Открыть (вайб)", callback_data=f"vibe_start:{project_id}"),
            ],
            [
                InlineKeyboardButton(text="📤 Скачать zip", callback_data=f"vibe_zip:{project_id}"),
            ],
            [
                InlineKeyboardButton(text="❌ Удалить проект", callback_data=f"vibe_delete:{project_id}"),
            ],
            [
                InlineKeyboardButton(text="🔙 К списку", callback_data="vibe_list"),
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


def vibe_files_inline(files: list[str]) -> InlineKeyboardMarkup:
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
        InlineKeyboardButton(text="🔙 Назад", callback_data="vibe_back_to_project"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def file_actions_inline(fname: str) -> InlineKeyboardMarkup:
    fid = _register_file_id(fname)
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👁 Смотреть код", callback_data=f"vfb:{fid}:view"),
                InlineKeyboardButton(text="📥 Скачать", callback_data=f"vfb:{fid}:download"),
            ],
            [InlineKeyboardButton(text="🗑 Удалить", callback_data=f"vfb:{fid}:delete_prompt")],
            [InlineKeyboardButton(text="🔙 К списку файлов", callback_data="vibe_files_list")],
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
            InlineKeyboardButton(text=f"🐍 {fname}", callback_data=f"vfb:{fid}:run"),
        ])
    buttons.append([
        InlineKeyboardButton(text="💻 Своя команда", callback_data="vibe_terminal_start"),
    ])
    buttons.append([
        InlineKeyboardButton(text="❌ Отмена", callback_data="vibe_noop"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def vibe_stop_run_inline() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⏹ Остановить", callback_data="vibe_stop_process")],
        ]
    )


def terminal_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="📁 Дерево файлов"),
                KeyboardButton(text="⌛ Активные"),
            ],
            [KeyboardButton(text="🚪 Выйти из терминала")],
        ],
        resize_keyboard=True,
        persistent=True,
    )


def interactive_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text="↩ Enter"),
                KeyboardButton(text="⏮ Ctrl+C"),
            ],
            [
                KeyboardButton(text="⌛ Активные"),
                KeyboardButton(text="⏹ Остановить"),
            ],
            [KeyboardButton(text="🚪 Выйти")],
        ],
        resize_keyboard=True,
        persistent=True,
    )
