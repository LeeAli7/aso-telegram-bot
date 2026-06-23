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
        "cancel": " Отмена",
        "back_to_settings": "← Настройки",
        "mm_back_to_modalities": "← К модальностям",
        "mm_back_to_providers": "← К провайдерам",

        "chat_clear": "Очистить историю",
        "chat_sessions": "Сессии",
        "chat_new": "Новый чат",
        "chat_compare": "Сравнить",
        "chat_switch_provider": "Сменить модель",
        "chat_home": "Главная",

        "vibe_new_project": " Новый проект",
        "vibe_my_projects": "Мои проекты",
        "vibe_files": "Файлы",
        "vibe_tree": "Дерево файлов",
        "vibe_run": "Запустить",
        "vibe_terminal": "Терминал",
        "vibe_active": "Активные",
        "vibe_delete_project": "Удалить проект",
        "vibe_exit": "Выйти из режима",
        "vibe_download": "Скачать проект",
        "vibe_download_zip": "Скачать zip",
        "vibe_open_project": "Открыть (вайб)",
        "vibe_confirm_delete": " Да, удалить",
        "vibe_confirm_delete_btn": " Да, удалить проект",
        "vibe_no_projects_btn": "(нет проектов)",

        "terminal_exit": "Выйти из терминала",
        "interactive_exit": "Выйти",
        "interactive_stop": "Остановить",
        "interactive_enter": "Enter",
        "interactive_ctrlc": "Ctrl+C",

        "compare_exit": " Выйти из сравнения",
        "compare_switch": "Сменить провайдеров",
        "compare_min_providers": " Нужно минимум 2 провайдера для сравнения.\nДобавь ещё провайдера через меню провайдеров.",
        "compare_select_provider": "Выбери провайдера — после выбора можно будет выбрать модель:",
        "compare_select_model": "Выбери модель для <b>{provider}</b>:",
        "compare_go": " Сравнить!",
        "compare_go_disabled": " Сравнить (мин. 2)",
        "compare_active_title": "<b>Режим сравнения активен</b>\nПровайдеры: {names}\n\nТеперь отправь любое сообщение — оно будет отправлено всем выбранным провайдерам.\nНажми « Выйти» чтобы выключить режим.",
        "compare_ready_prompt": " Отправь сообщение для сравнения",
        "compare_cancelled": " Режим сравнения отменён.",
        "compare_exited": " Режим сравнения выключен.",
        "compare_no_selection": " Нет выбранных провайдеров. Начни заново.",
        "compare_need_text": "Пожалуйста, отправь текстовое сообщение.",
        "compare_results_title": "<b>Сравнение ответов</b>",
        "compare_results_progress": "<b>Сравнение ответов</b> ({done}/{total})",
        "compare_ready_label": " Сравнение готово",
        "compare_aborted_label": " Сравнение прервано",
        "compare_no_results": " Ни один провайдер не вернул ответа.",
        "compare_abort": " Прервать",
        "compare_back_providers": "Назад к провайдерам",
        "compare_choose_providers": "Выбери 2+ провайдера и модели для сравнения.",
        "compare_provider_selected": " {name} (модель выбрана)",
        "compare_provider_nomodel": "{name} (выбери модель)",

        "providers_add": " Добавить провайдера",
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

        "lang_changed": " Язык изменён на Русский",
        "main_menu": "Главное меню",
        "help_title": "Справка по боту",
        "vibe_choose_project": "Выбери проект для работы:",
        "empty_project": "(пустой проект)",
        "vibe_no_projects": "У тебя пока нет проектов.\nСоздай первый через « Новый проект».",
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
        "providers_added": " Провайдер «{name}» добавлен!\n{active_hint}",
        "providers_first_active": " Сделан активным (первый провайдер)",
        "providers_empty": "У тебя пока нет провайдеров.\nНажми  Добавить провайдера",
        "providers_list_title": "Твои провайдеры:\nВыбери для управления:",
        "providers_not_found": "Провайдер не найден",
        "providers_status_active": " Активный",
        "providers_status_inactive": " Неактивный",
        "providers_detail": (
            "Статус: {status}\n"
        ),
        "providers_prompt_yes": "есть",
        "providers_prompt_no": "нет",
        "providers_empty_short": "У тебя пока нет провайдеров.",
        "providers_switch_title": "Выбери активного провайдера:",
        "providers_switched": " Теперь активен: <b>{name}</b>",
        "providers_switched_toast": "Переключено на {name}",
        "providers_delete_confirm": " Удалить этого провайдера и всю его историю сообщений?",
        "providers_deleted_already": "Провайдер уже удалён",
        "providers_deleted": " Провайдер «{name}» удалён.\n Активным стал: {next}",
        "providers_deleted_solo": " Провайдер «{name}» удалён.",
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
        "providers_updated": " {field} обновлено!",
        "providers_err_url": "❌ Некорректный URL. Должен начинаться с http:// или https://",
        "providers_err_key": "❌ API ключ слишком короткий (минимум 6 символов).",
        "providers_err_temp_number": "❌ Введи число от 0.0 до 2.0",
        "providers_err_temp_value": "❌ Температура должна быть от 0.0 до 2.0",
        "providers_err_context_int": "❌ Введи число от 1 до 200",
        "providers_err_context_value": "❌ Введи целое число от 1 до 200",

        # --- Vibe Messages ---
        "vibe_new_project_name": "Введи название проекта:\n<i>Например: my_bot, web_shop, telegram_parser</i>",
        "vibe_project_name_error": " Название должно быть от 1 до 64 символов. Попробуй снова:",
        "vibe_project_desc_prompt": "Кратко опиши проект (необязательно).\nИли отправь «-» чтобы пропустить:",
        "vibe_project_created": (
            " Проект <b>{name}</b> создан!\n\n"
            "Рабочая папка готова. Просто описывай что хочешь сделать — "
            "я буду создавать файлы прямо в проекте."
        ),
        "chat_how_can_i_help": "Чем могу помочь?",
        "help_text": (
            "<b>Справка по боту {bot_name}</b>\n\n"
            "<b>Главное меню</b>\n"
            "Чат — начать общение с ИИ\n"
            "Настройки — провайдеры, язык\n"
            "Вайбкодинг — создание проектов с помощью ИИ\n"
            "Помощь — эта справка\n\n"
            "<b>В режиме чата</b>\n"
            "Очистить историю — удалить историю текущей сессии\n"
            "Сессии — просмотр, переключение, переименование сессий\n"
            "Новый чат — начать чистый диалог\n"
            "Сравнить — сравнить ответы нескольких провайдеров на один запрос\n"
            "Главная — вернуться в главное меню\n\n"
            "<b>Режим сравнения</b>\n"
            "Выбери 2+ провайдера, отправь сообщение — получишь ответы от каждого.\n"
            "Кнопка «Прервать» останавливает ожидание и показывает готовые ответы.\n"
            "«Сменить провайдеров» — вернуться к выбору.\n"
            "«Выйти из сравнения» — выход в чат.\n\n"
            "<b>В режиме вайбкодинга</b>\n"
            "Новый проект — создать проект (название + промпт)\n"
            "Мои проекты — список и управление проектами\n"
            "Дерево файлов — структура проекта\n"
            "Терминал — запуск команд в проекте\n"
            "Запустить — выполнить Python-файл\n\n"
            "<b>Мультимодальность</b>\n"
            "• Отправь фото — бот опишет его\n"
            "• Отправь голосовое — расшифрует и ответит\n"
            "• Отправь GIF/видео/кружок — проанализирует\n"
            "• Отправь .py/.txt/.md файл — прочитает и обсудит\n\n"
            "<b>В группах</b>\n"
            "Бот отвечает на упоминания.\n\n"
            "<b>Команды</b>\n"
            "/start — перезапуск бота\n"
            "/help — эта справка\n"
            "/reasoning — вкл/выкл показ «мыслей» модели\n"
            "/public — вкл/выкл публичный режим в группе\n"
            "/rename &lt;название&gt; — переименовать текущую сессию"
        ),
        "public_on": " включён",
        "public_off": " выключен",
        "public_disabled": "выключен",
        "group_public_status": "Твой публичный режим: {status}.\n\nКогда включён — другие участники могут использовать твой API (отвечая на твои сообщения или если у них нет своего).",
        "group_public_nobody": " Никто в группе не включил публичный режим.",
        "group_public_title": " <b>Публичный доступ в группе:</b>",
        "group_public_no_provider": "(нет активного провайдера)",
        "group_public_disabled_label": " <i>Выключен:</i>",
        "group_start": (
            "Привет! Я AI-бот этой группы.\n\n"
            "Чтобы я отвечал, упомяни меня по имени: Асо, Асик и т.д.\n"
            "Или ответь на моё сообщение — я тоже среагирую.\n\n"
            "Команды:\n"
            "/public — включить/выключить СВОЙ публичный режим\n"
            "/public_status — кто в группе расшарил свой API"
        ),
        "vibe_unspecified": "не указано",
        "vibe_no_files_yet": "(файлов пока нет)",
        "vibe_no_active_project": "Нет активного проекта.",
        "vibe_project_not_found": "Проект не найден.",
        "vibe_projects_count": "Твои проекты ({count}):",
        "vibe_has_history": (
            "У тебя есть история диалога по проекту <b>{name}</b>.\n"
            "Продолжить с того места или начать заново?"
        ),
        "vibe_continue_btn": " Продолжить",
        "vibe_restart_btn": " Начать заново",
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
        "vibe_delete_file_confirm": " Удалить файл <b>{filename}</b>?",
        "vibe_file_deleted": " Файл <b>{filename}</b> удалён.",
        "vibe_file_delete_failed": " Не удалось удалить <b>{filename}</b>.",
        "vibe_running": "Запускаю {filename}...",
        "vibe_empty_output": "(пусто)",
        "vibe_exit_code": "Код",
        "vibe_running_label": "Запускаю...",
        "vibe_running_heartbeat": "Выполняется... ({secs} сек)",
        "vibe_timeout_warning": "Процесс выполняется более {secs} сек без вывода.",
        "vibe_stop_hint_short": "Нажми кнопку ниже чтобы прервать.",
        "vibe_process_done": "Выполнено (код {code})",
        "vibe_process_error": "❌ Завершено с ошибкой (код {code})",
        "vibe_download_empty": " Проект пустой — создай хотя бы один файл!",
        "vibe_delete_project_confirm": " Удалить текущий проект? Все файлы будут удалены безвозвратно.",
        "vibe_delete_project_confirm_short": " Удалить проект? Все файлы будут удалены безвозвратно.",
        "vibe_project_deleted": " Проект удалён.",
        "vibe_no_more_projects": "Проектов больше нет.",
        "vibe_packing": "Упаковываю архив...",
        "vibe_choose_file": "Какой файл запустить?",
        "vibe_process_stopped": " Процесс остановлен.",
        "vibe_no_process": "Нет активного процесса.",
        "vibe_no_active_processes": " Нет активных процессов.",
        "vibe_last_process_exit": " Нет активных процессов.\nПоследний: завершён с кодом {code}",
        "vibe_active_processes_title": " <b>Активные процессы:</b>",
        "vibe_interactive_mode_label": " интеракт",
        "vibe_process_running_label": " запущен",
        "vibe_stop_hint": "<code>/stop</code> или кнопка  для остановки",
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
        "vibe_not_a_zip": " Не удалось обработать файл.",
        "vibe_import_error": " Ошибка при распаковке: {error}",
        "vibe_import_success": (
            " Проект <b>{name}</b> импортирован!\n"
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
        "vibe_invalid_filename": " Некорректное имя файла.",
        "vibe_cmd_not_found": " Команда не найдена: <code>{cmd}</code>",
        "vibe_launch_error": " Ошибка запуска: {error}",
        "vibe_sent_sigint": "Отправлен Ctrl+C (SIGINT)",
        "vibe_process_ended": "Процесс завершился.",
        "vibe_run_hint": "Нажми на файл из проекта для запуска:",
        "vibe_imported_from": "Импортировано из {name}",
        "vibe_project_tree": "<b>{name}</b>\n{desc}\n\n<pre>{tree}</pre>",
        "vibe_file_view": "<b>{filename}</b>:\n<pre>{content}</pre>",

        # --- Translation keys for keyboards/menus ---
        "vibe_file_actions_view": "Смотреть код",
        "vibe_file_actions_download": "Скачать",
        "vibe_file_actions_delete": " Удалить",
        "vibe_file_actions_list": "К списку файлов",
        "vibe_file_actions_confirm_delete": " Да, удалить",
        "vibe_run_own_command": "Своя команда",
        "vibe_stop": " Остановить",
        "vibe_launched": "{label} <b>{desc}</b>",

        # --- Inline button labels ---
        "providers_back": "Назад",
        "providers_activate": "Сделать активным",
        "providers_edit_btn": "Редактировать",
        "providers_delete_btn": " Удалить",
        "providers_edit_name": "Название",
        "providers_edit_model": "Модель",
        "providers_edit_base_url": "Base URL",
        "providers_edit_api_key": "API Key",
        "providers_edit_sys_prompt": "Системный промпт",
        "providers_edit_temperature": "Температура",
        "providers_edit_context": "Контекст",
        "providers_edit_caps": "Возможности",
        "providers_caps_title": "Возможности провайдера:\n\nОтметь, что умеет модель:",
        "providers_cap_vision": " Изображения (vision)",
        "providers_cap_stt": " Голос  текст (STT)",
        "providers_cap_tts": " Текст  голос (TTS)",
        "providers_cap_documents": " Документы",
        "providers_caps_done": " Готово",
        "providers_delete_yes": " Да, удалить",
        "providers_delete_cancel": " Отмена",

        # --- Multimodal ---
        "multimodal_title": "<b>Мультимодальность</b>\n\nВыбери, какой тип медиа настроить:",
        "multimodal_vision": " Фото",
        "multimodal_video": " Видео",
        "multimodal_stt": " Голос  текст",
        "multimodal_tts": " Текст  голос",
        "multimodal_documents": " Документы",
        "multimodal_web_search": " Поиск в интернете",
        "multimodal_use_main": "Использовать основного провайдера",
        "multimodal_edit": "Изменить",
        "multimodal_setup": "Настроить",
        "multimodal_not_configured": "не настроен",
        "multimodal_no_model": " У провайдера нет моделей. Сначала добавь модель в Провайдеры.",
        "multimodal_main_provider": "Основной провайдер",
        "multimodal_custom": "Свой провайдер",
        "multimodal_choose_provider": "Выбери провайдера для {modality}:",
        "multimodal_choose_model": "Введи название модели (или «-» чтобы использовать модель провайдера):",
        "multimodal_reset": "Использовать основного провайдера",
        "multimodal_reset_done": " Для этой модальности используется основной провайдер",
        "multimodal_set_done": " {modality} настроен: <b>{name}</b> ({model})",
        "multimodal_not_supported": "Твой основной провайдер не поддерживает {modality}. Настрой отдельного в Настройки  Мультимодальность.",

        #  Управление моделями 
        "models_title": " Модели провайдера <b>{name}</b>",
        "models_add": " Добавить модель",
        "models_add_name": "Введи название модели (например: gpt-4o, deepseek-chat):",
        "models_add_temperature": "Введи температуру (0.0–2.0):",
        "models_add_context": "Введи контекст (количество сообщений, 1–200):",
        "models_added": " Модель <b>{name}</b> добавлена к провайдеру {provider}.",
        "models_no_provider": " Провайдер не найден.",
        "models_err_name": "❌ Название не может быть пустым.",
        "models_err_temperature": "❌ Введи число от 0.0 до 2.0.",
        "models_err_context": "❌ Введи число от 1 до 200.",
        "models_set_default": " Сделать основной",
        "models_default_label": "основная",
        "models_default_set": " <b>{name}</b> теперь основная модель.",
        "models_delete": " Удалить",
        "models_deleted": " Модель <b>{name}</b> удалена.",
        "models_not_found": " Модель не найдена.",
        "models_caps": " Возможности",
        "models_caps_title": " Возможности модели <b>{name}</b>",
        "models_list": " Модели",
        "models_field_temperature": " Температура",
        "models_field_context": " Контекст",
        "models_field_default": " Основная",

        "modality_vision": "фото",
        "modality_video": "видео",
        "modality_stt": "распознавание голоса",
        "modality_tts": "озвучку текста",
        "modality_documents": "документы",
        "modality_web_search": "поиск в интернете",

        # --- Chat Mode Streaming ---
        "thinking": " <i>Думаю...</i>",
        "thinking_processing": " <i>Размышляет...</i>",
        "thinking_thoughts": " <i>Размышления:</i>",
        "done": " Готово.",
        "stopped": " Остановлено.",
        "error": " Ошибка: {error}",
        "empty_response": " Пустой ответ.",
        "cancel_gen": " Останавливаю генерацию...",

        # --- Chat Mode Messages ---
        "chat_enter": "<i>Режим чата</i>\n\nЯ отвечу только здесь.\nПросто напишите сообщение.",
        "chat_no_provider": " У вас нет активного провайдера. Сначала добавьте провайдер в Провайдеры.",
        "history_cleared": " История в этой сессии очищена.",
        "new_chat_started": "<i>Новый чат</i> — чистая история.",
        "no_sessions": "У тебя пока нет сессий.",
        "sessions_title": "<b>Твои сессии:</b>\nВыбери, чтобы переключиться:",
        "provider_first": "Сначала добавь провайдера.",
        "no_providers_yet": "У тебя пока нет провайдеров.",
        "no_models_provider": "У этого провайдера ещё нет моделей. Сначала добавь в Настройки  Провайдеры.",
        "choose_model": "Выбери модель:",
        "model_not_found": " Модель не найдена.",
        "provider_not_found": " Провайдер не найден.",
        "model_switched": " Модель переключена на <b>{model}</b>",
        "model_active": "Теперь активна модель <b>{model}</b>.",
        "chat_main_menu": "Главное меню чата:",
        "main_menu": "Главное меню",
        "no_active_provider": " Нет активного провайдера.",
        "press_chat": "Нажми «Чат» в меню, чтобы начать общение.",
        "group_no_provider": "Ни у кого в группе нет доступного провайдера.\nПопроси кого-нибудь включить /public или добавь свой API боту в личку.",
        "no_provider_private": "У тебя нет активного провайдера.\nЗайди в Провайдеры и добавь один.",
        "provider_first": "Сначала добавь провайдера.",
        "no_providers_yet": "У тебя пока нет провайдеров.",
        "no_models_provider": "У этого провайдера ещё нет моделей. Сначала добавь в Настройки  Провайдеры.",

        # --- Multimodal ---
        "analyzing_image": " <i>Анализирую изображение...</i>",
        "analyzing_animation": " <i>Анализирую анимацию...</i>",
        "analyzing_video": " <i>Анализирую видео...</i>",
        "analyzing_video_note": " <i>Анализирую видеосообщение...</i>",
        "analyzing_image_project": " <i>Анализирую изображение в контексте проекта...</i>",
        "transcription_label": " <i>Расшифровка:</i>",
        "whisper_unavailable": " Whisper недоступен у этого провайдера.\nПопробуй написать текстом или подключи провайдер с поддержкой Whisper.",
        "failed_get_photo": " Не удалось получить фото.",
        "file_unavailable": "Файл недоступен (возможно, удалён или истёк).",
        "download_error": "Ошибка при скачивании файла: {error}",
        "audio_transcription_failed": " Не удалось расшифровать аудио (ошибка {status_code}).\nПровайдер не поддерживает Whisper.",
        "audio_transcription_error": " Ошибка при расшифровке аудио: {error}",
        "video_too_large": " Видео слишком большое для прямой отправки.\nПришли, пожалуйста, скриншот или опиши текстом, что хочешь узнать.",
        "unsupported_file": " Файл <code>{file_name}</code> получен, но этот тип не поддерживается напрямую.\nПопробуй отправить .txt, .py, .js, .md или изображение.",
        "archive_received": " Получен архив <code>{file_name}</code>.\n\nЧтобы импортировать его как проект — перейди в Вайбкодинг и отправь архив там.",
        "session_name_default": "Новый чат",
        "session_switched": " Переключено на: <b>{name}</b>\n<b>Твои сессии:</b>",
        "session_created": " Создана: <b>{name}</b>\n<b>Твои сессии:</b>",
        "session_created_toast": "Новая сессия создана",
        "session_deleted": " Удалена: <b>{name}</b>\n<b>Твои сессии:</b>",
        "session_deleted_toast": "Сессия удалена",
        "session_deleted_empty": " Сессия удалена.",
        "session_not_found": "Сессия не найдена",
        "session_not_yours": "Это не твоя сессия",
        "session_rename_title": " <b>Переименовать сессию</b>\n\nТекущее название: <b>{name}</b>\n\n <b>Просто напиши новое название</b>",
        "session_renamed": " Сессия переименована: <b>{name}</b>",
        "session_rename_failed": " Не удалось переименовать.",
        "session_select_toast": "Сессия: {name}",
        "cmd_rename_usage": " Используй: <code>/rename Название</code>",
        "session_something_wrong": " Что-то пошло не так. Попробуй еще раз.",
        "session_empty_name": " Название не может быть пустым. Напиши название:",
        "no_provider_sessions": "Сначала добавь провайдера.",
        "session_btn_new": " Сессия",
        "session_new": " Сессия",
        "session_delete": " Удалить",
        "session_delete_yes": "Да, удалить",
        "session_delete_no": "Отмена",
        "session_delete_confirm_text": "🗑️ <b>Удалить сессию</b> «{name}»?",
        "session_rename": "Переименовать",
        "session_switch": "Переключить",
        "providers_menu_title": "<b>Твои провайдеры</b>",
        "sessions_list_title": "<b>Твои сессии:</b>",
        "ready": "Готово.",

        # --- AI Client errors ---
        "ai_error_status": "⚠️ Ошибка {status_code}: {error_msg}",
        "ai_error_timeout": "⚠️ Провайдер не ответил вовремя (timeout 180s).",
        "ai_error_connection": "⚠️ Не удалось подключиться к {base_url}. Проверь URL.",
        "ai_error_connection_detail": "⚠️ Ошибка подключения: {error}",
        "ai_error_unexpected": "⚠️ Неожиданная ошибка: {error}",
        "ai_error_whisper_status": "⚠️ Whisper ошибка {status_code}: {msg}",
        "ai_error_whisper_connection": "⚠️ Не удалось подключиться к Whisper API ({url})",
        "ai_error_transcription": "⚠️ Ошибка транскрипции: {error}",

        # --- Provider validation ---
        "provider_err_no_base_url": "Base URL не указан",
        "provider_err_no_api_key": "API Key не указан",
        "provider_err_no_model": "Model не указана",

        # --- Security errors ---
        "security_empty_command": "Пустая команда",
        "security_blacklisted": "Команда '{base}' запрещена (чёрный список)",
        "security_not_whitelisted": "Команда '{base}' не входит в белый список",
        "security_forbidden_symbol": "Запрещённый символ в: '{token}'",
        "security_substitution_forbidden": "Substitition operators запрещены",

        # --- Circuit breaker ---
        "provider_temporarily_blocked": "⚠️ Провайдер временно недоступен\n(слишком много ошибок).\nПопробуй через {remaining} сек.",

        # --- Vibe errors ---
        "vibe_process_launch_error": "⚠️ Ошибка при запуске процесса.",
        "vibe_delete_file_not_found": "⚠️ Не удалось удалить <code>{file}</code>: файл не найден",
        "vibe_path_outside_project": "⚠️ <code>{path}</code> — путь вне проекта, сохранение запрещено",
        "vibe_save_error": "⚠️ Не удалось сохранить <code>{path}</code>: {error}",

        # --- Multimodal default prompts ---
        "mm_default_photo_prompt": "Опиши это изображение.",
        "mm_default_animation_prompt": "Опиши эту анимацию. Что на ней происходит?",
        "mm_default_video_prompt": "Опиши это видео. Что на нём происходит, какие ключевые моменты?",
        "mm_default_video_prompt_short": "Опиши это видео. Что на нём происходит?",
        "mm_audio_transcript_header": "Расшифровка аудио: {transcript}",
        "mm_default_vibe_image_prompt": "Опиши это изображение в контексте проекта.",

        # --- Other ---
        "owner_only_command": "⛔ Команда только для владельца.",
        "vibe_empty_files": "(пусто — нет файлов)",
        "orchestrator_error": "⚠️ Ошибка: {error}",
        "orchestrator_no_api_key": "🔒 Нет API-ключа",
        "orchestrator_empty_response": "(пустой ответ)",
        "mm_default_video_note_prompt": "Опиши это видеосообщение. Что на нём происходит?",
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
        "cancel": " Cancel",
        "back_to_settings": "← Settings",
        "mm_back_to_modalities": "← To modalities",
        "mm_back_to_providers": "← To providers",

        "chat_clear": "Clear history",
        "chat_sessions": "Sessions",
        "chat_new": "New chat",
        "chat_compare": "Compare",
        "chat_switch_provider": "Switch model",
        "chat_home": "Home",

        "vibe_new_project": " New project",
        "vibe_my_projects": "My projects",
        "vibe_files": "Files",
        "vibe_tree": "File tree",
        "vibe_run": "Run",
        "vibe_terminal": "Terminal",
        "vibe_active": "Active",
        "vibe_delete_project": "Delete project",
        "vibe_exit": "Exit mode",
        "vibe_download": "Download project",
        "vibe_download_zip": "Download zip",
        "vibe_open_project": "Open (vibe)",
        "vibe_confirm_delete": " Yes, delete",
        "vibe_confirm_delete_btn": " Yes, delete project",
        "vibe_no_projects_btn": "(no projects)",

        "terminal_exit": "Exit terminal",
        "interactive_exit": "Exit",
        "interactive_stop": "Stop",
        "interactive_enter": "Enter",
        "interactive_ctrlc": "Ctrl+C",

        "compare_exit": " Exit comparison",
        "compare_switch": "Switch providers",
        "compare_min_providers": " Need at least 2 providers to compare.\nAdd another provider through the providers menu.",
        "compare_select_provider": "Choose a provider — you'll pick a model next:",
        "compare_select_model": "Choose model for <b>{provider}</b>:",
        "compare_go": " Compare!",
        "compare_go_disabled": " Compare (min. 2)",
        "compare_active_title": "<b>Compare mode active</b>\nProviders: {names}\n\nNow send any message — it will be sent to all selected providers.\nPress « Exit» to turn off the mode.",
        "compare_ready_prompt": " Send a message to compare",
        "compare_cancelled": " Compare mode cancelled.",
        "compare_exited": " Compare mode exited.",
        "compare_no_selection": " No providers selected. Start over.",
        "compare_need_text": "Please send a text message.",
        "compare_results_title": "<b>Comparing responses</b>",
        "compare_results_progress": "<b>Comparing responses</b> ({done}/{total})",
        "compare_ready_label": " Comparison ready",
        "compare_aborted_label": " Comparison aborted",
        "compare_no_results": " No provider returned a response.",
        "compare_abort": " Abort",
        "compare_back_providers": "Back to providers",
        "compare_choose_providers": "Choose 2+ providers and models to compare.",
        "compare_provider_selected": " {name} (model selected)",
        "compare_provider_nomodel": "{name} (pick model)",

        "providers_add": " Add provider",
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

        "lang_changed": " Language changed to English",
        "main_menu": "Main Menu",
        "help_title": "Bot help",
        "vibe_choose_project": "Choose a project to work on:",
        "empty_project": "(empty project)",
        "vibe_no_projects": "You don't have any projects yet.\nCreate one via « New project».",
        "vibe_welcome": "<b>Vibe Coding</b>\n\nCreate projects with AI assistance. All files are saved in an isolated workspace.",

        # --- Vibe Messages ---
        "vibe_new_project_name": "Enter the project name:\n<i>Example: my_bot, web_shop, telegram_parser</i>",
        "vibe_project_name_error": " Name must be between 1 and 64 characters. Try again:",
        "vibe_project_desc_prompt": "Briefly describe the project (optional).\nOr send «-» to skip:",
        "vibe_project_created": (
            " Project <b>{name}</b> created!\n\n"
            "Working folder is ready. Just describe what you want to do — "
            "I'll create files directly in the project."
        ),
        "chat_how_can_i_help": "How can I help?",
        "help_text": (
            "<b>Help for {bot_name}</b>\n\n"
            "<b>Main Menu</b>\n"
            "Chat — start talking to AI\n"
            "Settings — providers, language\n"
            "Vibe Coding — create projects with AI\n"
            "Help — this help\n\n"
            "<b>In Chat Mode</b>\n"
            "Clear history — delete current session history\n"
            "Sessions — view, switch, rename sessions\n"
            "New chat — start a clean dialog\n"
            "Compare — compare responses from multiple providers\n"
            "Home — return to main menu\n\n"
            "<b>Compare Mode</b>\n"
            "Choose 2+ providers, send a message — get responses from each.\n"
            "«Abort» button stops waiting and shows ready responses.\n"
            "«Switch providers» — return to selection.\n"
            "«Exit comparison» — exit to chat.\n\n"
            "<b>In Vibe Coding Mode</b>\n"
            "New project — create a project (name + prompt)\n"
            "My projects — list and manage projects\n"
            "File tree — project structure\n"
            "Terminal — run commands in the project\n"
            "Run — execute Python file\n\n"
            "<b>Multimodal</b>\n"
            "• Send a photo — the bot will describe it\n"
            "• Send voice — transcribes and responds\n"
            "• Send GIF/video — analyzes\n"
            "• Send .py/.txt/.md file — reads and discusses\n\n"
            "<b>In Groups</b>\n"
            "The bot replies to mentions.\n\n"
            "<b>Commands</b>\n"
            "/start — restart bot\n"
            "/help — this help\n"
            "/reasoning — toggle model thinking display\n"
            "/public — toggle public mode in group\n"
            "/rename &lt;name&gt; — rename current session"
        ),
        "public_on": " enabled",
        "public_off": " disabled",
        "public_disabled": "disabled",
        "group_public_status": "Your public mode: {status}.\n\nWhen enabled — other members can use your API (by replying to your messages or if they don't have their own).",
        "group_public_nobody": " Nobody in this group has public mode enabled.",
        "group_public_title": " <b>Public access in group:</b>",
        "group_public_no_provider": "(no active provider)",
        "group_public_disabled_label": " <i>Disabled:</i>",
        "group_start": (
            "Hi! I'm this group's AI bot.\n\n"
            "To get my attention, mention me by name.\n"
            "Or reply to one of my messages — I'll respond.\n\n"
            "Commands:\n"
            "/public — toggle YOUR public mode\n"
            "/public_status — who in the group shares their API"
        ),
        "vibe_unspecified": "not specified",
        "vibe_no_files_yet": "(no files yet)",
        "vibe_no_active_project": "No active project.",
        "vibe_project_not_found": "Project not found.",
        "vibe_projects_count": "Your projects ({count}):",
        "vibe_has_history": (
            "You have a dialog history for project <b>{name}</b>.\n"
            "Continue from where you left off or start over?"
        ),
        "vibe_continue_btn": " Continue",
        "vibe_restart_btn": " Start over",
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
        "vibe_delete_file_confirm": " Delete file <b>{filename}</b>?",
        "vibe_file_deleted": " File <b>{filename}</b> deleted.",
        "vibe_file_delete_failed": " Could not delete <b>{filename}</b>.",
        "vibe_running": "Running {filename}...",
        "vibe_empty_output": "(empty)",
        "vibe_exit_code": "Exit code",
        "vibe_running_label": "Starting...",
        "vibe_running_heartbeat": "Running... ({secs}s)",
        "vibe_timeout_warning": "Process has been running for {secs}s without output.",
        "vibe_stop_hint_short": "Press the stop button below.",
        "vibe_process_done": "Completed (code {code})",
        "vibe_process_error": "❌ Exited with error (code {code})",
        "vibe_download_empty": " The project is empty — create at least one file!",
        "vibe_delete_project_confirm": " Delete current project? All files will be permanently deleted.",
        "vibe_delete_project_confirm_short": " Delete project? All files will be permanently deleted.",
        "vibe_project_deleted": " Project deleted.",
        "vibe_no_more_projects": "No more projects.",
        "vibe_packing": "Packing archive...",
        "vibe_choose_file": "Which file to run?",
        "vibe_process_stopped": " Process stopped.",
        "vibe_no_process": "No active process.",
        "vibe_no_active_processes": " No active processes.",
        "vibe_last_process_exit": " No active processes.\nLast one: exited with code {code}",
        "vibe_active_processes_title": " <b>Active processes:</b>",
        "vibe_interactive_mode_label": " interactive",
        "vibe_process_running_label": " running",
        "vibe_stop_hint": "<code>/stop</code> or the  button to stop",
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
        "vibe_not_a_zip": " Could not process the file.",
        "vibe_import_error": " Unpacking error: {error}",
        "vibe_import_success": (
            " Project <b>{name}</b> imported!\n"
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
        "vibe_invalid_filename": " Invalid file name.",
        "vibe_cmd_not_found": " Command not found: <code>{cmd}</code>",
        "vibe_launch_error": " Launch error: {error}",
        "vibe_sent_sigint": "Sent Ctrl+C (SIGINT)",
        "vibe_process_ended": "Process finished.",
        "vibe_run_hint": "Click a project file to run it:",
        "vibe_imported_from": "Imported from {name}",
        "vibe_project_tree": "<b>{name}</b>\n{desc}\n\n<pre>{tree}</pre>",
        "vibe_file_view": "<b>{filename}</b>:\n<pre>{content}</pre>",

        # --- Translation keys for keyboards/menus ---
        "vibe_file_actions_view": "View code",
        "vibe_file_actions_download": "Download",
        "vibe_file_actions_delete": " Delete",
        "vibe_file_actions_list": "Back to files",
        "vibe_file_actions_confirm_delete": " Yes, delete",
        "vibe_run_own_command": "Custom command",
        "vibe_stop": " Stop",
        "vibe_launched": "{label} <b>{desc}</b>",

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
        "providers_added": " Provider «{name}» added!\n{active_hint}",
        "providers_first_active": " Set as active (first provider)",
        "providers_empty": "You don't have any providers yet.\nPress  Add provider",
        "providers_list_title": "Your providers:\nChoose to manage:",
        "providers_not_found": "Provider not found",
        "providers_status_active": " Active",
        "providers_status_inactive": " Inactive",
        "providers_detail": "Status: {status}",
        "providers_prompt_yes": "yes",
        "providers_prompt_no": "no",
        "providers_empty_short": "You don't have any providers yet.",
        "providers_switch_title": "Choose an active provider:",
        "providers_switched": " Now active: <b>{name}</b>",
        "providers_switched_toast": "Switched to {name}",
        "providers_delete_confirm": " Delete this provider and all its message history?",
        "providers_deleted_already": "Provider already deleted",
        "providers_deleted": " Provider «{name}» deleted.\n Now active: {next}",
        "providers_deleted_solo": " Provider «{name}» deleted.",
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
        "providers_updated": " {field} updated!",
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
        "providers_delete_btn": " Delete",
        "providers_edit_name": "Name",
        "providers_edit_model": "Model",
        "providers_edit_base_url": "Base URL",
        "providers_edit_api_key": "API Key",
        "providers_edit_sys_prompt": "System prompt",
        "providers_edit_temperature": "Temperature",
        "providers_edit_context": "Context",
        "providers_edit_caps": "Capabilities",
        "providers_caps_title": "Provider capabilities:\n\nCheck what the model supports:",
        "providers_cap_vision": " Images (vision)",
        "providers_cap_stt": " Speech  text (STT)",
        "providers_cap_tts": " Text  speech (TTS)",
        "providers_cap_documents": " Documents",
        "providers_caps_done": " Done",
        "providers_delete_yes": " Yes, delete",
        "providers_delete_cancel": " Cancel",

        # --- Multimodal ---
        "multimodal_title": "<b>Multimodal</b>\n\nChoose which media type to configure:",
        "multimodal_vision": " Photos",
        "multimodal_video": " Video",
        "multimodal_stt": " Speech  text",
        "multimodal_tts": " Text  speech",
        "multimodal_documents": " Documents",
        "multimodal_web_search": " Web Search",
        "multimodal_use_main": "Use main provider",
        "multimodal_edit": "Change",
        "multimodal_setup": "Set up",
        "multimodal_not_configured": "not configured",
        "multimodal_no_model": " Provider has no models. Add a model in Providers first.",
        "multimodal_main_provider": "Main provider",
        "multimodal_custom": "Custom provider",
        "multimodal_choose_provider": "Choose provider for {modality}:",
        "multimodal_choose_model": "Enter model name (or «-» to use provider's default model):",
        "multimodal_reset": "Use main provider",
        "multimodal_reset_done": " Using main provider for this modality",
        "multimodal_set_done": " {modality} set up: <b>{name}</b> ({model})",
        "multimodal_not_supported": "Your main provider doesn't support {modality}. Set up a specialized one in Settings  Multimodal.",

        #  Model management 
        "models_title": " Models of <b>{name}</b>",
        "models_add": " Add model",
        "models_add_name": "Enter model name (e.g. gpt-4o, deepseek-chat):",
        "models_add_temperature": "Enter temperature (0.0–2.0):",
        "models_add_context": "Enter context (number of messages, 1–200):",
        "models_added": " Model <b>{name}</b> added to {provider}.",
        "models_no_provider": " Provider not found.",
        "models_err_name": "❌ Name cannot be empty.",
        "models_err_temperature": "❌ Enter a number from 0.0 to 2.0.",
        "models_err_context": "❌ Enter a number from 1 to 200.",
        "models_set_default": " Set as default",
        "models_default_label": "default",
        "models_default_set": " <b>{name}</b> is now the default model.",
        "models_delete": " Delete",
        "models_deleted": " Model <b>{name}</b> deleted.",
        "models_not_found": " Model not found.",
        "models_caps": " Capabilities",
        "models_caps_title": " Capabilities of <b>{name}</b>",
        "models_list": " Models",
        "models_field_temperature": " Temperature",
        "models_field_context": " Context",
        "models_field_default": " Default",

        "modality_vision": "photos",
        "modality_video": "video",
        "modality_stt": "speech recognition",
        "modality_tts": "text-to-speech",
        "modality_documents": "documents",
        "modality_web_search": "web search",

        # --- Chat Mode Streaming ---
        "thinking": " <i>Thinking...</i>",
        "thinking_processing": " <i>Processing thoughts...</i>",
        "thinking_thoughts": " <i>Thoughts:</i>",
        "done": " Done.",
        "stopped": " Stopped.",
        "error": " Error: {error}",
        "empty_response": " Empty response.",
        "cancel_gen": " Stopping generation...",

        # --- Chat Mode Messages ---
        "chat_enter": "<i>Chat Mode</i>\n\nI'll reply only in this chat.\nJust send a message.",
        "chat_no_provider": " You don't have an active provider. Add one in Providers.",
        "history_cleared": " History in this session cleared.",
        "new_chat_started": "<i>New Chat</i> — clean history.",
        "no_sessions": "You don't have any sessions yet.",
        "sessions_title": "<b>Your Sessions:</b>\nChoose one to switch:",
        "provider_first": "Add a provider first.",
        "no_providers_yet": "You don't have any providers yet.",
        "no_models_provider": "This provider has no models yet. Add one in Settings  Providers.",
        "choose_model": "Choose a model:",
        "model_not_found": " Model not found.",
        "provider_not_found": " Provider not found.",
        "model_switched": " Model switched to <b>{model}</b>",
        "model_active": "Now active: <b>{model}</b>.",
        "chat_main_menu": "Chat Main Menu:",
        "main_menu": "Main Menu",
        "no_active_provider": " No active provider.",
        "press_chat": "Press «Chat» in the menu to start chatting.",
        "group_no_provider": "No one in this group has an available provider.\nAsk someone to enable /public or add their API to the bot in private.",
        "no_provider_private": "You don't have an active provider.\nGo to Providers and add one.",
        "provider_first": "Add a provider first.",
        "no_providers_yet": "You don't have any providers yet.",
        "no_models_provider": "This provider has no models yet. Add some in Settings  Providers.",

        # --- Multimodal ---
        "analyzing_image": " <i>Analyzing image...</i>",
        "analyzing_animation": " <i>Analyzing animation...</i>",
        "analyzing_video": " <i>Analyzing video...</i>",
        "analyzing_video_note": " <i>Analyzing video message...</i>",
        "analyzing_image_project": " <i>Analyzing image in project context...</i>",
        "transcription_label": " <i>Transcription:</i>",
        "whisper_unavailable": " Whisper is not available with this provider.\nTry sending text or connect a provider with Whisper support.",
        "failed_get_photo": " Could not get photo.",
        "file_unavailable": "File unavailable (may have been deleted or expired).",
        "download_error": "Error downloading file: {error}",
        "audio_transcription_failed": " Failed to transcribe audio (error {status_code}).\nProvider does not support Whisper.",
        "audio_transcription_error": " Error transcribing audio: {error}",
        "video_too_large": " Video is too large for direct sending.\nPlease send a screenshot or describe what you want to know.",
        "unsupported_file": " File <code>{file_name}</code> received, but this type is not directly supported.\nTry sending .txt, .py, .js, .md or an image.",
        "archive_received": " Archive <code>{file_name}</code> received.\n\nTo import it as a project, go to Vibe Coding and send the archive there.",
        "session_name_default": "New Chat",
        "session_switched": " Switched to: <b>{name}</b>\n<b>Your sessions:</b>",
        "session_created": " Created: <b>{name}</b>\n<b>Your sessions:</b>",
        "session_created_toast": "New session created",
        "session_deleted": " Deleted: <b>{name}</b>\n<b>Your sessions:</b>",
        "session_deleted_toast": "Session deleted",
        "session_deleted_empty": " Session deleted.",
        "session_not_found": "Session not found",
        "session_not_yours": "This is not your session",
        "session_rename_title": " <b>Rename session</b>\n\nCurrent name: <b>{name}</b>\n\n <b>Just type the new name</b>",
        "session_renamed": " Session renamed: <b>{name}</b>",
        "session_rename_failed": " Failed to rename.",
        "session_select_toast": "Session: {name}",
        "cmd_rename_usage": " Usage: <code>/rename Name</code>",
        "session_something_wrong": " Something went wrong. Try again.",
        "session_empty_name": " Name cannot be empty. Type a name:",
        "no_provider_sessions": "Add a provider first.",
        "ready": "Done.",
        "sessions_list_title": "<b>Your sessions:</b>",
        "session_btn_new": " Session",
        "session_new": " New Session",
        "session_delete": " Delete",
        "session_delete_yes": "Yes, delete",
        "session_delete_no": "Cancel",
        "session_delete_confirm_text": "🗑️ <b>Delete session</b> «{name}»?",
        "session_rename": "Rename",
        "session_switch": "Switch",
        "providers_menu_title": "<b>Your providers</b>",

        # --- AI Client errors ---
        "ai_error_status": "⚠️ Error {status_code}: {error_msg}",
        "ai_error_timeout": "⚠️ Provider did not respond in time (timeout 180s).",
        "ai_error_connection": "⚠️ Could not connect to {base_url}. Check the URL.",
        "ai_error_connection_detail": "⚠️ Connection error: {error}",
        "ai_error_unexpected": "⚠️ Unexpected error: {error}",
        "ai_error_whisper_status": "⚠️ Whisper error {status_code}: {msg}",
        "ai_error_whisper_connection": "⚠️ Could not connect to Whisper API ({url})",
        "ai_error_transcription": "⚠️ Transcription error: {error}",

        # --- Provider validation ---
        "provider_err_no_base_url": "Base URL not specified",
        "provider_err_no_api_key": "API Key not specified",
        "provider_err_no_model": "Model not specified",

        # --- Security errors ---
        "security_empty_command": "Empty command",
        "security_blacklisted": "Command '{base}' is forbidden (blacklist)",
        "security_not_whitelisted": "Command '{base}' is not in the whitelist",
        "security_forbidden_symbol": "Forbidden character in: '{token}'",
        "security_substitution_forbidden": "Substitution operators are forbidden",

        # --- Circuit breaker ---
        "provider_temporarily_blocked": "⚠️ Provider temporarily unavailable\n(too many errors).\nTry again in {remaining} sec.",

        # --- Vibe errors ---
        "vibe_process_launch_error": "⚠️ Error launching process.",
        "vibe_delete_file_not_found": "⚠️ Could not delete <code>{file}</code>: file not found",
        "vibe_path_outside_project": "⚠️ <code>{path}</code> — path is outside the project, saving denied",
        "vibe_save_error": "⚠️ Could not save <code>{path}</code>: {error}",

        # --- Multimodal default prompts ---
        "mm_default_photo_prompt": "Describe this image.",
        "mm_default_animation_prompt": "Describe this animation. What's happening in it?",
        "mm_default_video_prompt": "Describe this video. What's happening, what are the key moments?",
        "mm_default_video_prompt_short": "Describe this video. What's happening?",
        "mm_audio_transcript_header": "Audio transcript: {transcript}",
        "mm_default_vibe_image_prompt": "Describe this image in the context of the project.",

        # --- Other ---
        "owner_only_command": "⛔ Owner only command.",
        "vibe_empty_files": "(empty — no files)",
        "orchestrator_error": "⚠️ Error: {error}",
        "orchestrator_no_api_key": "🔒 No API key",
        "orchestrator_empty_response": "(empty response)",
        "mm_default_video_note_prompt": "Describe this video message. What's happening in it?",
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
