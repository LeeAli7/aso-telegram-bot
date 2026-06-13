"""
Многоязычная поддержка бота.
Использование: tr(user_or_lang, "key") или tr("ru", "key")
"""

TRANSLATIONS = {
    "ru": {
        # --- Меню ---
        "main_chat": "Чат",
        "main_settings": "Настройки",
        "main_vibe": "Вайбкодинг",
        "main_help": "Помощь",

        "settings_providers": "Провайдеры",
        "settings_language": "Язык",
        "settings_multimodal": "Мультимодальность",

        "back": "Назад",
        "cancel": "❌ Отмена",

        "chat_clear": "Очистить историю",
        "chat_sessions": "Сессии",
        "chat_new": "Новый чат",
        "chat_compare": "Сравнить",
        "chat_switch_provider": "Сменить модель",
        "chat_home": "Главная",

        "vibe_new_project": "➕ Новый проект",
        "vibe_my_projects": "Мои проекты",
        "vibe_files": "Файлы",
        "vibe_tree": "Дерево файлов",
        "vibe_run": "Запустить",
        "vibe_terminal": "Терминал",
        "vibe_active": "Активные",
        "vibe_delete_project": "Удалить проект",
        "vibe_exit": "Выйти из режима",
        "vibe_download": "Скачать проект",

        "terminal_exit": "Выйти из терминала",
        "interactive_exit": "Выйти",
        "interactive_stop": "Остановить",
        "interactive_enter": "Enter",
        "interactive_ctrlc": "Ctrl+C",

        "compare_exit": "❌ Выйти из сравнения",
        "compare_switch": "Сменить провайдеров",

        "providers_add": "➕ Добавить провайдера",
        "providers_my": "Мои провайдеры",
        "providers_switch": "Переключить провайдера",

        # --- Сообщения ---
        "start_first": "Я — <b>Асо</b>, твой ИИ-помощник.\n\nВыбери язык:",
        "start_existing": (
            "<b>Асо</b> — персональный ИИ-помощник\n\n"
            "<b>Чат</b> — общение с разными языковыми моделями\n"
            "<b>Вайбкодинг</b> — создание проектов в боте\n"
            "<b>Настройки</b> — провайдеры, язык\n"
            "<b>Помощь</b> — подсказки\n\n"
            "Выбери раздел в меню ниже:"
        ),
        "settings_title": "<b>Настройки</b>\n\nВыбери раздел:",
        "language_title": "<b>Язык / Language</b>\n\nВыбери язык:",

        "lang_changed": "✅ Язык изменён на <b>Русский</b>",
        "main_menu": "Главное меню",
        "help_title": "Справка по боту",
        "vibe_choose_project": "Выбери проект для работы:",
        "vibe_no_projects": "У тебя пока нет проектов.\nСоздай первый через «➕ Новый проект».",
        "vibe_welcome": "<b>Вайбкодинг</b>\n\nЗдесь ты можешь создавать проекты с помощью ИИ. Все файлы сохраняются в изолированном рабочем пространстве.",
        # --- Provider Messages ---
        "providers_title": "Управление провайдерами:",
        "providers_step1": (
            "Шаг 1/7 — Введи название провайдера (алиас).\n"
            "Например: OpenAI, Groq, Local Llama"
        ),
        "providers_step1_short": "Шаг 1/7 — Введи название провайдера.",
        "providers_step2": (
            "Шаг 2/7 — Введи Base URL провайдера.\n"
            "Например:\n"
            "https://api.openai.com/v1\n"
            "http://localhost:11434/v1"
        ),
        "providers_err_url_format": "❌ Некорректный URL. Должен начинаться с http:// или https://\nПример: https://api.openai.com",
        "providers_step3": "Шаг 3/7 — Введи API ключ.\nДля локального Ollama введи: ollama",
        "providers_err_key_short": "❌ API ключ слишком короткий (минимум 6 символов). Введи корректный ключ.",
        "providers_step4": (
            "Шаг 4/7 — Введи название модели.\n"
            "Например:\n"
            "gpt-4o\n"
            "claude-sonnet-4\n"
            "llama-3.1-70b"
        ),
        "providers_step5": "Шаг 5/7 — Введи системный промпт (необязательно).\nИли напиши «-» чтобы пропустить.",
        "providers_step6": "Шаг 6/7 — Введи температуру (от 0.0 до 2.0).\nРекомендую 0.7. Чем выше — тем креативнее.",
        "providers_err_temp_range": "❌ Введи число от 0.0 до 2.0. Например: 0.7",
        "providers_step7": "Шаг 7/7 — Сколько последних сообщений помнить?\nРекомендую 20. Больше = дольше и дороже.",
        "providers_err_context_range": "❌ Введи целое число от 1 до 200. Например: 20",
        "providers_added": "✅ Провайдер «{name}» добавлен!\n{active_hint}",
        "providers_first_active": "🟢 Сделан активным (первый провайдер)",
        "providers_empty": "У тебя пока нет провайдеров.\nНажми ➕ Добавить провайдера",
        "providers_list_title": "Твои провайдеры:\nВыбери для управления:",
        "providers_not_found": "Провайдер не найден",
        "providers_status_active": "🟢 Активный",
        "providers_status_inactive": "⚪ Неактивный",
        "providers_detail": (
            "Статус: {status}\n"
        ),
        "providers_prompt_yes": "есть",
        "providers_prompt_no": "нет",
        "providers_empty_short": "У тебя пока нет провайдеров.",
        "providers_switch_title": "Выбери активного провайдера:",
        "providers_switched": "✅ Теперь активен: <b>{name}</b>",
        "providers_switched_toast": "Переключено на {name}",
        "providers_delete_confirm": "⚠️ Удалить этого провайдера и всю его историю сообщений?",
        "providers_deleted_already": "Провайдер уже удалён",
        "providers_deleted": "🗑 Провайдер «{name}» удалён.\n🟢 Активным стал: {next}",
        "providers_deleted_solo": "🗑 Провайдер «{name}» удалён.",
        "providers_edit_title": "Выбери, что хочешь изменить:",
        "providers_edit_name": "Введи новое название провайдера:",
        "providers_edit_base_url": "Введи новый Base URL:",
        "providers_edit_api_key": "Введи новый API ключ:",
        "providers_edit_model": "Введи название модели:",
        "providers_edit_system_prompt": "Введи системный промпт (или '-' чтобы удалить):",
        "providers_edit_temperature": "Введи температуру (от 0.0 до 2.0):",
        "providers_edit_context": "Введи количество сообщений в контексте (1-200):",
        "providers_field_name": "Название",
        "providers_field_base_url": "Base URL",
        "providers_field_api_key": "***",
        "providers_field_model": "Модель",
        "providers_field_system_prompt": "Системный промпт",
        "providers_field_temperature": "Температура",
        "providers_field_context": "Контекст",
        "providers_updated": "✅ {field} обновлено!",
        "providers_err_url": "❌ Некорректный URL. Должен начинаться с http:// или https://",
        "providers_err_key": "❌ API ключ слишком короткий (минимум 6 символов).",
        "providers_err_temp_number": "❌ Введи число от 0.0 до 2.0",
        "providers_err_temp_value": "❌ Температура должна быть от 0.0 до 2.0",
        "providers_err_context_int": "❌ Введи число от 1 до 200",
        "providers_err_context_value": "❌ Введи целое число от 1 до 200",

        # --- Vibe Messages ---
        "vibe_new_project_name": "Введи название проекта:\n<i>Например: my_bot, web_shop, telegram_parser</i>",
        "vibe_project_name_error": "⚠️ Название должно быть от 1 до 64 символов. Попробуй снова:",
        "vibe_project_desc_prompt": "Кратко опиши проект (необязательно).\nИли отправь «-» чтобы пропустить:",
        "vibe_project_created": (
            "✅ Проект <b>{name}</b> создан!\n\n"
            "Рабочая папка готова. Просто описывай что хочешь сделать — "
            "я буду создавать файлы прямо в проекте."
        ),
        "vibe_no_active_project": "Нет активного проекта.",
        "vibe_project_not_found": "Проект не найден.",
        "vibe_projects_count": "Твои проекты ({count}):",
        "vibe_has_history": (
            "У тебя есть история диалога по проекту <b>{name}</b>.\n"
            "Продолжить с того места или начать заново?"
        ),
        "vibe_continue_btn": "▶️ Продолжить",
        "vibe_restart_btn": "🔄 Начать заново",
        "vibe_entered_project": (
            "Вошёл в проект <b>{name}</b>.\n\n"
            "Описывай задачу — я создам нужные файлы!"
        ),
        "vibe_continue_project": "Продолжаю работу над <b>{name}</b>.\nИстория диалога сохранена.",
        "vibe_restart_project": "Начинаю заново в проекте <b>{name}</b>.",
        "vibe_files_count": "Файлы проекта <b>{name}</b> ({count}):",
        "vibe_file_actions": "<b>{filename}</b> ({size} байт)\n\nВыбери действие:",
        "vibe_file_read_error": "Не удалось прочитать файл.",
        "vibe_file_truncated": "... (файл обрезан)",
        "vibe_delete_file_confirm": "🗑 Удалить файл <b>{filename}</b>?",
        "vibe_file_deleted": "🗑 Файл <b>{filename}</b> удалён.",
        "vibe_file_delete_failed": "⚠️ Не удалось удалить <b>{filename}</b>.",
        "vibe_running": "Запускаю {filename}...",
        "vibe_empty_output": "(пусто)",
        "vibe_exit_code": "Код",
        "vibe_download_empty": "⚠️ Проект пустой — создай хотя бы один файл!",
        "vibe_delete_project_confirm": "⚠️ Удалить текущий проект? Все файлы будут удалены безвозвратно.",
        "vibe_delete_project_confirm_short": "⚠️ Удалить проект? Все файлы будут удалены безвозвратно.",
        "vibe_project_deleted": "🗑️ Проект удалён.",
        "vibe_no_more_projects": "Проектов больше нет.",
        "vibe_packing": "Упаковываю архив...",
        "vibe_choose_file": "Какой файл запустить?",
        "vibe_process_stopped": "⏹ Процесс остановлен.",
        "vibe_no_process": "Нет активного процесса.",
        "vibe_no_active_processes": "⚡ Нет активных процессов.",
        "vibe_last_process_exit": "⚡ Нет активных процессов.\nПоследний: завершён с кодом {code}",
        "vibe_active_processes_title": "⚡ <b>Активные процессы:</b>",
        "vibe_interactive_mode_label": "⌨ интеракт",
        "vibe_process_running_label": "▶ запущен",
        "vibe_stop_hint": "<code>/stop</code> или кнопка ⏹ для остановки",
        "vibe_terminal_instructions": (
            "<b>Терминал</b> — папка <code>{dir}</code>\n\n"
            "Вводи команды. Для интерактивных программ (python, nano, калькуляторы) "
            "бот войдёт в интерактивный режим — твои сообщения пойдут в stdin процесса."
        ),
        "vibe_exit_terminal": "Вышел из терминала.",
        "vibe_no_project_retry": "Нет активного проекта. Выйди и зайди заново.",
        "vibe_interactive_mode_intro": (
            "<b>Интерактивный режим</b> — все сообщения идут в stdin процесса.\n"
            "Кнопки внизу: Enter, Ctrl+C, Остановить, Выйти."
        ),
        "vibe_exit_interactive": "Вышел из интерактивного режима.",
        "vibe_no_provider": "У тебя нет активного провайдера.\nЗайди в Провайдеры и добавь один.",
        "vibe_current_tree": "Текущая структура:",
        "vibe_created_files_label": "<i>Созданные файлы (нажми чтобы скачать):</i>",
        "vibe_not_a_zip": "⚠️ Не удалось обработать файл.",
        "vibe_import_error": "⚠️ Ошибка при распаковке: {error}",
        "vibe_import_success": (
            "✅ Проект <b>{name}</b> импортирован!\n"
            "Распаковано файлов: {count}\n\n"
            "<pre>{tree}</pre>"
        ),
        "vibe_file_saved": (
            "Файл <code>{name}</code> сохранён в проект.\n"
            "Теперь можешь описать что с ним делать."
        ),
        "vibe_image_saved": "Изображение <code>{name}</code> сохранено в проект.",
        "vibe_file_received": "Файл <code>{name}</code> получен.\nУкажи что с ним нужно сделать.",
        "vibe_download_unavailable": "Файл больше не доступен для скачивания.",
        "vibe_file_not_found_msg": "Файл не найден (возможно, удалён).",
        "vibe_sending_file": "Отправляю {name}...",
        "vibe_invalid_filename": "⚠️ Некорректное имя файла.",
        "vibe_cmd_not_found": "⚠️ Команда не найдена: <code>{cmd}</code>",
        "vibe_launch_error": "⚠️ Ошибка запуска: {error}",
        "vibe_sent_sigint": "Отправлен Ctrl+C (SIGINT)",
        "vibe_process_ended": "Процесс завершился.",
        "vibe_run_hint": "Нажми на файл из проекта для запуска:",
        "vibe_imported_from": "Импортировано из {name}",
        "vibe_project_tree": "<b>{name}</b>\n{desc}\n\n<pre>{tree}</pre>",
        "vibe_file_view": "<b>{filename}</b>:\n<pre>{content}</pre>",

        # --- Inline button labels ---
        "providers_back": "Назад",
        "providers_activate": "Сделать активным",
        "providers_edit_btn": "Редактировать",
        "providers_delete_btn": "❌ Удалить",
        "providers_edit_name": "Название",
        "providers_edit_model": "Модель",
        "providers_edit_base_url": "Base URL",
        "providers_edit_api_key": "API Key",
        "providers_edit_sys_prompt": "Системный промпт",
        "providers_edit_temperature": "Температура",
        "providers_edit_context": "Контекст",
        "providers_edit_caps": "Возможности",
        "providers_caps_title": "Возможности провайдера:\n\nОтметь, что умеет модель:",
        "providers_cap_vision": "📷 Изображения (vision)",
        "providers_cap_stt": "🎤 Голос → текст (STT)",
        "providers_cap_tts": "🔊 Текст → голос (TTS)",
        "providers_cap_documents": "📄 Документы",
        "providers_caps_done": "✅ Готово",
        "providers_delete_yes": "✅ Да, удалить",
        "providers_delete_cancel": "❌ Отмена",

        # --- Multimodal ---
        "multimodal_title": "<b>Мультимодальность</b>\n\nВыбери, какой тип медиа настроить:",
        "multimodal_vision": "📷 Изображения",
        "multimodal_stt": "🎤 Голос → текст",
        "multimodal_tts": "🔊 Текст → голос",
        "multimodal_documents": "📄 Документы",
        "multimodal_use_main": "Использовать основного провайдера",
        "multimodal_edit": "Изменить",
        "multimodal_setup": "Настроить",
        "multimodal_not_configured": "не настроен",
        "multimodal_no_model": "❌ У провайдера нет моделей. Сначала добавь модель в Провайдеры.",
        "multimodal_main_provider": "Основной провайдер",
        "multimodal_custom": "Свой провайдер",
        "multimodal_choose_provider": "Выбери провайдера для {modality}:",
        "multimodal_choose_model": "Введи название модели (или «-» чтобы использовать модель провайдера):",
        "multimodal_reset": "Использовать основного провайдера",
        "multimodal_reset_done": "✅ Для этой модальности используется основной провайдер",
        "multimodal_set_done": "✅ {modality} настроен: <b>{name}</b> ({model})",
        "multimodal_not_supported": "Твой основной провайдер не поддерживает {modality}. Настрой отдельного в Настройки → Мультимодальность.",

        # ── Управление моделями ──
        "models_title": "📦 Модели провайдера <b>{name}</b>",
        "models_add": "➕ Добавить модель",
        "models_add_name": "Введи название модели (например: gpt-4o, deepseek-chat):",
        "models_add_temperature": "Введи температуру (0.0–2.0):",
        "models_add_context": "Введи контекст (количество сообщений, 1–200):",
        "models_added": "✅ Модель <b>{name}</b> добавлена к провайдеру {provider}.",
        "models_no_provider": "❌ Провайдер не найден.",
        "models_err_name": "❌ Название не может быть пустым.",
        "models_err_temperature": "❌ Введи число от 0.0 до 2.0.",
        "models_err_context": "❌ Введи число от 1 до 200.",
        "models_set_default": "⭐ Сделать основной",
        "models_default_label": "основная",
        "models_default_set": "✅ <b>{name}</b> теперь основная модель.",
        "models_delete": "🗑 Удалить",
        "models_deleted": "🗑 Модель <b>{name}</b> удалена.",
        "models_not_found": "❌ Модель не найдена.",
        "models_caps": "🛠 Возможности",
        "models_caps_title": "🛠 Возможности модели <b>{name}</b>",
        "models_list": "📦 Модели",
        "models_field_temperature": "🌡 Температура",
        "models_field_context": "📏 Контекст",
        "models_field_default": "⭐ Основная",

        "modality_vision": "изображения",
        "modality_stt": "распознавание голоса",
        "modality_tts": "озвучку текста",
        "modality_documents": "документы",
    },
    "en": {
        # --- Menu ---
        "main_chat": "Chat",
        "main_settings": "Settings",
        "main_vibe": "Vibe Coding",
        "main_help": "Help",

        "settings_providers": "Providers",
        "settings_language": "Language",
        "settings_multimodal": "Multimodal",

        "back": "Back",
        "cancel": "❌ Cancel",

        "chat_clear": "Clear history",
        "chat_sessions": "Sessions",
        "chat_new": "New chat",
        "chat_compare": "Compare",
        "chat_switch_provider": "Switch model",
        "chat_home": "Home",

        "vibe_new_project": "➕ New project",
        "vibe_my_projects": "My projects",
        "vibe_files": "Files",
        "vibe_tree": "File tree",
        "vibe_run": "Run",
        "vibe_terminal": "Terminal",
        "vibe_active": "Active",
        "vibe_delete_project": "Delete project",
        "vibe_exit": "Exit mode",
        "vibe_download": "Download project",

        "terminal_exit": "Exit terminal",
        "interactive_exit": "Exit",
        "interactive_stop": "Stop",
        "interactive_enter": "Enter",
        "interactive_ctrlc": "Ctrl+C",

        "compare_exit": "❌ Exit comparison",
        "compare_switch": "Switch providers",

        "providers_add": "➕ Add provider",
        "providers_my": "My providers",
        "providers_switch": "Switch provider",

        # --- Messages ---
        "start_first": "I'm <b>Aso</b>, your AI assistant.\n\nChoose your language:",
        "start_existing": (
            "<b>Aso</b> — personal AI assistant\n\n"
            "<b>Chat</b> — talk to different language models\n"
            "<b>Vibe Coding</b> — create projects in the bot\n"
            "<b>Settings</b> — providers, language\n"
            "<b>Help</b> — tips and commands\n\n"
            "Choose a section from the menu below:"
        ),
        "settings_title": "<b>Settings</b>\n\nChoose a section:",
        "language_title": "<b>Language / Язык</b>\n\nChoose your language:",

        "lang_changed": "✅ Language changed to <b>English</b>",
        "main_menu": "Main Menu",
        "help_title": "Bot help",
        "vibe_choose_project": "Choose a project to work on:",
        "vibe_no_projects": "You don't have any projects yet.\nCreate one via «➕ New project».",
        "vibe_welcome": "<b>Vibe Coding</b>\n\nCreate projects with AI assistance. All files are saved in an isolated workspace.",

        # --- Vibe Messages ---
        "vibe_new_project_name": "Enter the project name:\n<i>Example: my_bot, web_shop, telegram_parser</i>",
        "vibe_project_name_error": "⚠️ Name must be between 1 and 64 characters. Try again:",
        "vibe_project_desc_prompt": "Briefly describe the project (optional).\nOr send «-» to skip:",
        "vibe_project_created": (
            "✅ Project <b>{name}</b> created!\n\n"
            "Working folder is ready. Just describe what you want to do — "
            "I'll create files directly in the project."
        ),
        "vibe_no_active_project": "No active project.",
        "vibe_project_not_found": "Project not found.",
        "vibe_projects_count": "Your projects ({count}):",
        "vibe_has_history": (
            "You have a dialog history for project <b>{name}</b>.\n"
            "Continue from where you left off or start over?"
        ),
        "vibe_continue_btn": "▶️ Continue",
        "vibe_restart_btn": "🔄 Start over",
        "vibe_entered_project": (
            "Entered project <b>{name}</b>.\n\n"
            "Describe the task — I'll create the files you need!"
        ),
        "vibe_continue_project": "Resuming work on <b>{name}</b>.\nDialog history preserved.",
        "vibe_restart_project": "Starting over in project <b>{name}</b>.",
        "vibe_files_count": "Files in project <b>{name}</b> ({count}):",
        "vibe_file_actions": "<b>{filename}</b> ({size} bytes)\n\nChoose an action:",
        "vibe_file_read_error": "Could not read the file.",
        "vibe_file_truncated": "... (file truncated)",
        "vibe_delete_file_confirm": "🗑 Delete file <b>{filename}</b>?",
        "vibe_file_deleted": "🗑 File <b>{filename}</b> deleted.",
        "vibe_file_delete_failed": "⚠️ Could not delete <b>{filename}</b>.",
        "vibe_running": "Running {filename}...",
        "vibe_empty_output": "(empty)",
        "vibe_exit_code": "Exit code",
        "vibe_download_empty": "⚠️ The project is empty — create at least one file!",
        "vibe_delete_project_confirm": "⚠️ Delete current project? All files will be permanently deleted.",
        "vibe_delete_project_confirm_short": "⚠️ Delete project? All files will be permanently deleted.",
        "vibe_project_deleted": "🗑️ Project deleted.",
        "vibe_no_more_projects": "No more projects.",
        "vibe_packing": "Packing archive...",
        "vibe_choose_file": "Which file to run?",
        "vibe_process_stopped": "⏹ Process stopped.",
        "vibe_no_process": "No active process.",
        "vibe_no_active_processes": "⚡ No active processes.",
        "vibe_last_process_exit": "⚡ No active processes.\nLast one: exited with code {code}",
        "vibe_active_processes_title": "⚡ <b>Active processes:</b>",
        "vibe_interactive_mode_label": "⌨ interactive",
        "vibe_process_running_label": "▶ running",
        "vibe_stop_hint": "<code>/stop</code> or the ⏹ button to stop",
        "vibe_terminal_instructions": (
            "<b>Terminal</b> — folder <code>{dir}</code>\n\n"
            "Enter commands. For interactive programs (python, nano, calculators) "
            "the bot enters interactive mode — your messages go to the process stdin."
        ),
        "vibe_exit_terminal": "Exit terminal.",
        "vibe_no_project_retry": "No active project. Exit and re-enter.",
        "vibe_interactive_mode_intro": (
            "<b>Interactive mode</b> — all messages go to the process stdin.\n"
            "Buttons below: Enter, Ctrl+C, Stop, Exit."
        ),
        "vibe_exit_interactive": "Exited interactive mode.",
        "vibe_no_provider": "You don't have an active provider.\nGo to Providers and add one.",
        "vibe_current_tree": "Current structure:",
        "vibe_created_files_label": "<i>Created files (click to download):</i>",
        "vibe_not_a_zip": "⚠️ Could not process the file.",
        "vibe_import_error": "⚠️ Unpacking error: {error}",
        "vibe_import_success": (
            "✅ Project <b>{name}</b> imported!\n"
            "Unpacked files: {count}\n\n"
            "<pre>{tree}</pre>"
        ),
        "vibe_file_saved": (
            "File <code>{name}</code> saved to the project.\n"
            "Now describe what to do with it."
        ),
        "vibe_image_saved": "Image <code>{name}</code> saved to the project.",
        "vibe_file_received": "File <code>{name}</code> received.\nSpecify what to do with it.",
        "vibe_download_unavailable": "File is no longer available for download.",
        "vibe_file_not_found_msg": "File not found (may have been deleted).",
        "vibe_sending_file": "Sending {name}...",
        "vibe_invalid_filename": "⚠️ Invalid file name.",
        "vibe_cmd_not_found": "⚠️ Command not found: <code>{cmd}</code>",
        "vibe_launch_error": "⚠️ Launch error: {error}",
        "vibe_sent_sigint": "Sent Ctrl+C (SIGINT)",
        "vibe_process_ended": "Process finished.",
        "vibe_run_hint": "Click a project file to run it:",
        "vibe_imported_from": "Imported from {name}",
        "vibe_project_tree": "<b>{name}</b>\n{desc}\n\n<pre>{tree}</pre>",
        "vibe_file_view": "<b>{filename}</b>:\n<pre>{content}</pre>",

        # --- Provider Messages ---
        "providers_title": "Provider Management:",
        "providers_step1": "Step 1/7 — Enter provider name (alias).\nExample: OpenAI, Groq, Local Llama",
        "providers_step1_short": "Step 1/7 — Enter provider name.",
        "providers_step2": "Step 2/7 — Enter provider Base URL.\nExamples:\nhttps://api.openai.com/v1\nhttp://localhost:11434/v1",
        "providers_err_url_format": "❌ Invalid URL. Must start with http:// or https://\nExample: https://api.openai.com",
        "providers_step3": "Step 3/7 — Enter API key.\nFor local Ollama enter: ollama",
        "providers_err_key_short": "❌ API key too short (minimum 6 characters). Enter a valid key.",
        "providers_step4": "Step 4/7 — Enter model name.\nExamples:\ngpt-4o\nclaude-sonnet-4\nllama-3.1-70b",
        "providers_step5": "Step 5/7 — Enter system prompt (optional).\nOr type «-» to skip.",
        "providers_step6": "Step 6/7 — Enter temperature (0.0 to 2.0).\nRecommended: 0.7. Higher = more creative.",
        "providers_err_temp_range": "❌ Enter a number from 0.0 to 2.0. Example: 0.7",
        "providers_step7": "Step 7/7 — How many recent messages to remember?\nRecommended: 20. More = slower and more expensive.",
        "providers_err_context_range": "❌ Enter an integer from 1 to 200. Example: 20",
        "providers_added": "✅ Provider «{name}» added!\n{active_hint}",
        "providers_first_active": "🟢 Set as active (first provider)",
        "providers_empty": "You don't have any providers yet.\nPress ➕ Add provider",
        "providers_list_title": "Your providers:\nChoose to manage:",
        "providers_not_found": "Provider not found",
        "providers_status_active": "🟢 Active",
        "providers_status_inactive": "⚪ Inactive",
        "providers_detail": "Status: {status}",
        "providers_prompt_yes": "yes",
        "providers_prompt_no": "no",
        "providers_empty_short": "You don't have any providers yet.",
        "providers_switch_title": "Choose an active provider:",
        "providers_switched": "✅ Now active: <b>{name}</b>",
        "providers_switched_toast": "Switched to {name}",
        "providers_delete_confirm": "⚠️ Delete this provider and all its message history?",
        "providers_deleted_already": "Provider already deleted",
        "providers_deleted": "🗑 Provider «{name}» deleted.\n🟢 Now active: {next}",
        "providers_deleted_solo": "🗑 Provider «{name}» deleted.",
        "providers_edit_title": "Choose what to change:",
        "providers_edit_name": "Enter new provider name:",
        "providers_edit_base_url": "Enter new Base URL:",
        "providers_edit_api_key": "Enter new API key:",
        "providers_edit_model": "Enter model name:",
        "providers_edit_system_prompt": "Enter system prompt (or '-' to remove):",
        "providers_edit_temperature": "Enter temperature (0.0 to 2.0):",
        "providers_edit_context": "Enter number of context messages (1-200):",
        "providers_field_name": "Name",
        "providers_field_base_url": "Base URL",
        "providers_field_api_key": "***",
        "providers_field_model": "Model",
        "providers_field_system_prompt": "System prompt",
        "providers_field_temperature": "Temperature",
        "providers_field_context": "Context",
        "providers_updated": "✅ {field} updated!",
        "providers_err_url": "❌ Invalid URL. Must start with http:// or https://",
        "providers_err_key": "❌ API key too short (minimum 6 characters).",
        "providers_err_temp_number": "❌ Enter a number from 0.0 to 2.0",
        "providers_err_temp_value": "❌ Temperature must be between 0.0 and 2.0",
        "providers_err_context_int": "❌ Enter a number from 1 to 200",
        "providers_err_context_value": "❌ Enter an integer from 1 to 200",

        # --- Inline button labels ---
        "providers_back": "Back",
        "providers_activate": "Activate",
        "providers_edit_btn": "Edit",
        "providers_delete_btn": "❌ Delete",
        "providers_edit_name": "Name",
        "providers_edit_model": "Model",
        "providers_edit_base_url": "Base URL",
        "providers_edit_api_key": "API Key",
        "providers_edit_sys_prompt": "System prompt",
        "providers_edit_temperature": "Temperature",
        "providers_edit_context": "Context",
        "providers_edit_caps": "Capabilities",
        "providers_caps_title": "Provider capabilities:\n\nCheck what the model supports:",
        "providers_cap_vision": "📷 Images (vision)",
        "providers_cap_stt": "🎤 Speech → text (STT)",
        "providers_cap_tts": "🔊 Text → speech (TTS)",
        "providers_cap_documents": "📄 Documents",
        "providers_caps_done": "✅ Done",
        "providers_delete_yes": "✅ Yes, delete",
        "providers_delete_cancel": "❌ Cancel",

        # --- Multimodal ---
        "multimodal_title": "<b>Multimodal</b>\n\nChoose which media type to configure:",
        "multimodal_vision": "📷 Images",
        "multimodal_stt": "🎤 Speech → text",
        "multimodal_tts": "🔊 Text → speech",
        "multimodal_documents": "📄 Documents",
        "multimodal_use_main": "Use main provider",
        "multimodal_edit": "Change",
        "multimodal_setup": "Set up",
        "multimodal_not_configured": "not configured",
        "multimodal_no_model": "❌ Provider has no models. Add a model in Providers first.",
        "multimodal_main_provider": "Main provider",
        "multimodal_custom": "Custom provider",
        "multimodal_choose_provider": "Choose provider for {modality}:",
        "multimodal_choose_model": "Enter model name (or «-» to use provider's default model):",
        "multimodal_reset": "Use main provider",
        "multimodal_reset_done": "✅ Using main provider for this modality",
        "multimodal_set_done": "✅ {modality} set up: <b>{name}</b> ({model})",
        "multimodal_not_supported": "Your main provider doesn't support {modality}. Set up a specialized one in Settings → Multimodal.",

        # ── Model management ──
        "models_title": "📦 Models of <b>{name}</b>",
        "models_add": "➕ Add model",
        "models_add_name": "Enter model name (e.g. gpt-4o, deepseek-chat):",
        "models_add_temperature": "Enter temperature (0.0–2.0):",
        "models_add_context": "Enter context (number of messages, 1–200):",
        "models_added": "✅ Model <b>{name}</b> added to {provider}.",
        "models_no_provider": "❌ Provider not found.",
        "models_err_name": "❌ Name cannot be empty.",
        "models_err_temperature": "❌ Enter a number from 0.0 to 2.0.",
        "models_err_context": "❌ Enter a number from 1 to 200.",
        "models_set_default": "⭐ Set as default",
        "models_default_label": "default",
        "models_default_set": "✅ <b>{name}</b> is now the default model.",
        "models_delete": "🗑 Delete",
        "models_deleted": "🗑 Model <b>{name}</b> deleted.",
        "models_not_found": "❌ Model not found.",
        "models_caps": "🛠 Capabilities",
        "models_caps_title": "🛠 Capabilities of <b>{name}</b>",
        "models_list": "📦 Models",
        "models_field_temperature": "🌡 Temperature",
        "models_field_context": "📏 Context",
        "models_field_default": "⭐ Default",

        "modality_vision": "images",
        "modality_stt": "speech recognition",
        "modality_tts": "text-to-speech",
        "modality_documents": "documents",
    },
}


def tr(user_or_lang, key, **fmt_kwargs):
    """
    Получить перевод строки по ключу.
    user_or_lang: объект User с полем language, или строка 'ru'/'en'
    """
    if hasattr(user_or_lang, "language"):
        lang = user_or_lang.language
    else:
        lang = str(user_or_lang)

    if lang not in TRANSLATIONS:
        lang = "ru"

    text = TRANSLATIONS[lang].get(key, TRANSLATIONS["ru"].get(key, key))
    if fmt_kwargs:
        text = text.format(**fmt_kwargs)
    return text


def get_lang(user_or_lang) -> str:
    """Получить строку языка из user или строки."""
    if hasattr(user_or_lang, "language"):
        return user_or_lang.language
    return str(user_or_lang) if user_or_lang else "ru"
