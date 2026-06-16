# Реструктуризация навигации: язык → меню, мультимодал → меню, back → на уровень назад

**Цель:** Перевести язык и выбор модальности в ReplyKeyboard, наладить back-навигацию (один уровень назад, не на главную).

---

## 1. Текущие болевые точки

### 1.1. Язык — inline, без back
`language_inline` — inline-клавиатура без кнопки «Назад». Единственный выход — reply-кнопка «Назад», которая кидает на **главное меню**, минуя настройки.

### 1.2. Мультимодальность — модальности в inline, не обновляются  
`multimodal_choice_inline` — inline-выбор модальности. Reply-клавиатура не меняется → кнопки «залипают».

### 1.3. Add/Back в inline съедают место  
В `multimodal_modality_inline` и `multimodal_models_inline` кнопки «Добавить» и «Назад» занимают строки в inline, хотя это действия, а не выбор.

### 1.4. Back → всегда на главную  
Глобальный хендлер `go_back` (F.text.in_({"Назад", "Back", ...})) делает `state.clear()` и показывает `main_menu`. Даже если пользователь был на 3-м уровне вложенности.

---

## 2. Новая навигация

### 2.1. Язык: ReplyKeyboardMenu + флаги

```
Settings Menu
  ↓ [Язык / Language]
Language Menu (ReplyKeyboard):
  [🇷🇺 Русский]
  [🇬🇧 English]
  [← Назад → Settings Menu]
```

**Изменения:**
- `keyboards/menus.py` — новая `language_menu(lang: str) -> ReplyKeyboardMarkup`  
  Кнопки: `"🇷🇺 Русский"`, `"🇬🇧 English"`, `tr(lang, "back")`
- `handlers/common.py` — новый текстовый хендлер для флагов + модификация `cmd_settings` показывать `language_menu` вместо `language_inline`
- `handlers/common.py` — `go_back` при `back_target == "language"` → в `settings_menu`
- `keyboards/__init__.py` — экспорт `language_menu` вместо `language_inline`
- `language_inline` — удалить (или оставить для совместимости, не импортить)

### 2.2. Мультимодальность: выбор модальности → ReplyKeyboard

```
Main Menu
  ↓ [Мультимодальность / Multimodal]
Modality Chooser (ReplyKeyboard):
  [📷 Фото / Photos] [🎥 Видео / Video]
  [🎤 Голос→текст / Speech→text] [🔊 Текст→голос / Text→speech]
  [🌐 Поиск в интернете / Web Search]
  [← Назад → Main Menu]
```

**Изменения:**
- `keyboards/menus.py` — новая `multimodal_choice_menu(lang: str) -> ReplyKeyboardMarkup`  
  Кнопки модальностей с эмодзи (📷 🎥 🎤 🔊 🌐) + `tr(lang, "back")`
- `handlers/common.py` — `cmd_multimodal_settings` показывает `multimodal_choice_menu` вместо `multimodal_choice_inline`
- `handlers/multimodal_settings.py` — новый текстовый хендлер для каждой модальности (по тексту с эмодзи или по `F.text.in_`) → запускает `_show_modality_settings`
- `handlers/multimodal_settings.py` — удалить `mm_choice` callback и `mm_choice_back` callback

### 2.3. Провайдеры/модели: inline только список, Add/Back в ReplyKeyboard

После выбора модальности (например «Фото»):

```
[Inline] Провайдеры для Фото:
  [Provider 1]  ← callback: mm_show_models:{photo}:{id1}
  [Provider 2]  ← callback: mm_show_models:{photo}:{id2}
  [Основной провайдер]  ← callback: mm_reset:{photo}

[ReplyKeyboard] Действия:
  [➕ Добавить провайдера]
  [← Назад → Modality Chooser]
```

После выбора провайдера:

```
[Inline] Модели для Provider 1 (Фото):
  [Model A]  ← callback: mm_set_model:{photo}:{idA}
  [Model B]  ← callback: mm_set_model:{photo}:{idB}

[ReplyKeyboard] Действия:
  [➕ Добавить модель]
  [← Назад → Provider List]
```

**Изменения:**

**A. Inline-клавиатуры (чистый список, без Add/Back):**
- `keyboards/menus.py` — изменить `multimodal_modality_inline` — убрать кнопки «Добавить провайдера», «Назад» и «Использовать основного»
- `keyboards/menus.py` — изменить `multimodal_models_inline` — убрать кнопки «Добавить модель» и «Назад»

**B. ReplyKeyboard для действий:**
- `keyboards/menus.py` — новая `mm_provider_actions(lang: str) -> ReplyKeyboardMarkup`  
  Кнопки: `tr(lang, "mm_add_provider")` + `tr(lang, "back")`
- `keyboards/menus.py` — новая `mm_model_actions(lang: str) -> ReplyKeyboardMarkup`  
  Кнопки: `tr(lang, "mm_add_model")` + `tr(lang, "back")`

**C. Хендлеры для Add/Back:**
- `handlers/multimodal_settings.py`:
  - Новый текстовый хендлер для «➕ Добавить провайдера» → `start_mm_add_provider`
  - Новый текстовый хендлер для «➕ Добавить модель» → `start_mm_add_model`
  - Новый текстовый хендлер для «← Назад» на уровне провайдеров → show modality chooser
  - Новый текстовый хендлер для «← Назад» на уровне моделей → show provider list
  - Хранить `mm_modality` и `mm_provider_id` в FSM data для контекста

### 2.4. Back-навигация: один уровень назад

**Проблема:** Глобальный `go_back` делает `state.clear()` + `main_menu`.

**Решение:**
1. Завести в `FSMContext` ключ `back_target: str | None` — устанавливается при входе в подменю
2. Новый хендлер для ReplyKeyboard «← Назад» — **только для новых меню** (язык, модальность, действия с провайдерами/моделями)
3. Старый `go_back` остаётся для существующих меню (Settings, Providers, Chat, Vibe) — он по-прежнему кидает на главную, что корректно для этих экранов

**Маппинг back_target → куда возвращаться:**

| back_target | Родительское меню | reply_markup |
|---|---|---|
| `"language"` | Настройки | `settings_menu(lang)` |
| `"multimodal_choice"` | Главное меню | `main_menu(lang)` |
| `"mm_providers"` | Выбор модальности | `multimodal_choice_menu(lang)` |
| `"mm_models"` | Список провайдеров | inline providers + `mm_provider_actions(lang)` |
| `None` / default | Главное меню | `main_menu(lang)` |

---

## 3. Пошаговый план реализации

### Task 1: «Language Menu» — ReplyKeyboard с флагами

**Файлы:** `keyboards/menus.py`, `handlers/common.py`, `keyboards/__init__.py`

**Шаги:**
1. Добавить `language_menu(lang)` в `keyboards/menus.py` — ReplyKeyboardMarkup с 🇷🇺 🇬🇧 + Back
2. Экспортировать `language_menu` из `keyboards/__init__.py`
3. В `handlers/common.py`:
   - В `cmd_settings` (или где показывается language_inline) — заменить на `language_menu`
   - Новый хендлер `F.text.in_({"🇷🇺 Русский", "🇬🇧 English"})` — повторяет логику `set_language` (обновляет user.language)
   - При установке языка из меню: обновить reply_markup на `settings_menu`
4. Удалить импорт `language_inline` из `handlers/common.py`

### Task 2: «Multimodal choice → ReplyKeyboard»

**Файлы:** `keyboards/menus.py`, `handlers/common.py`, `handlers/multimodal_settings.py`

**Шаги:**
1. Добавить `multimodal_choice_menu(lang)` в `keyboards/menus.py` — ReplyKeyboardMarkup с модальностями + Back
2. В `handlers/common.py`: `cmd_multimodal_settings` показывает `multimodal_choice_menu` вместо `multimodal_choice_inline`
3. В `handlers/multimodal_settings.py`:
   - Текстовый хендлер для каждой модальности: `F.text.in_([tr(lang, "multimodal_vision"), ...])` → запускает `_show_modality_settings` с `edit=False`
   - Удалить callback-хендлер `mm_choice` (он больше не нужен)
   - Удалить callback-хендлер `mm_choice_back`

### Task 3: «Inline providers/models — чистить от Add/Back»

**Файлы:** `keyboards/menus.py`, `handlers/multimodal_settings.py`

**Шаги:**
1. Изменить `multimodal_modality_inline`: убрать кнопки «Добавить провайдера», «Назад», «Использовать основного». Оставить только список провайдеров.
2. Изменить `multimodal_models_inline`: убрать кнопки «Добавить модель», «Назад». Оставить только список моделей.
3. Добавить `mm_provider_actions(lang)` — ReplyKeyboardMarkup с «➕ Добавить провайдера» и «← Назад»
4. Добавить `mm_model_actions(lang)` — ReplyKeyboardMarkup с «➕ Добавить модель» и «← Назад»

### Task 4: «ReplyKeyboard actions для мультимодала»

**Файлы:** `handlers/multimodal_settings.py`

**Шаги:**
1. В `_show_modality_settings`: после отправки inline-списка провайдеров показывать `mm_provider_actions(lang)` как reply_markup. Сохранять `back_target="mm_providers"` и `mm_modality` в FSM data.
2. В `mm_show_models`: после отправки inline-списка моделей показывать `mm_model_actions(lang)`. Сохранять `back_target="mm_models"` и `mm_modality`, `mm_provider_id` в FSM data.
3. Текстовый хендлер для «➕ Добавить провайдера»: читает `mm_modality` из FSM data → запускает AddProviderFSM.
4. Текстовый хендлер для «➕ Добавить модель»: читает `mm_modality`, `mm_provider_id` из FSM data → запускает AddModelFSM.
5. Текстовый хендлер для «← Назад» на уровне провайдеров (`back_target=="mm_providers"`): показать `multimodal_choice_menu(lang)`.
6. Текстовый хендлер для «← Назад» на уровне моделей (`back_target=="mm_models"`): показать inline провайдеров + `mm_provider_actions(lang)`.

### Task 5: «Back-навигация — связать всё»

**Файлы:** `handlers/common.py` (go_back)

**Шаги:**
1. В `go_back`: перед `state.clear()` и `main_menu`, проверить `back_target` из FSM data.
2. Если `back_target == "language"` → `settings_menu(lang)`, не чистить state (или чистить только nav-data).
3. Если `back_target == "mm_providers"` или `"mm_models"` — эти кейсы уже обрабатываются в Task 4 (отдельные текстовые хендлеры).
4. Для безопасности: после навигации удалять `back_target` из FSM data, чтобы повторное нажатие «Назад» шло на уровень выше.

**Примечание:** Это минимальное изменение `go_back`. Новые меню (язык, модальности) используют свои текстовые хендлеры. Старые меню продолжают работать как есть.

---

## 4. Переводы

Проверить, есть ли ключи в `services/translations.py`:
- `"back"` — ✅ есть
- `"settings_language"` — ✅ есть (текст кнопки «Язык»)
- Ключи модальностей — ✅ есть
- Ключи add provider/model — ✅ есть (`"mm_add_provider"`, `"mm_add_model"`)
- Эмодзи флагов — не ключи переводов, просто текст кнопок с unicode

**Создать новые ключи (если нужно):**
- `"mm_add_provider"` → {"ru": "➕ Добавить провайдера", "en": "➕ Add provider"}
- `"mm_add_model"` → {"ru": "➕ Добавить модель", "en": "➕ Add model"}

(Проверить — возможно уже есть, тогда использовать существующие)

---

## 5. Риски

1. **Конфликт с FSM**: AddProviderFSM и AddModelFSM используют свои стейты. При старте из текстового хендлера мультимодала, нужно сохранить `mm_modality` до завершения FSM, чтобы после создания вернуться в нужный контекст.
2. **Зацикливание Back**: Если `mm_providers` → back → `multimodal_choice_menu`, то оттуда по ReplyKeyboard «Назад» → `go_back` → `main_menu`. Это корректно, главное не создать бесконечный цикл.
3. **Совместимость с существующими хендлерами**: Старый `go_back` остаётся. Новые текстовые хендлеры для «← Назад» должны быть зарегистрированы ПЕРЕД `go_back` в роутере, чтобы aiogram выбирал их первыми.

---

## 6. Проверка

1. Запустить бота
2. Проверить выбор языка: Settings → Language → тык 🇷🇺 → язык сменился → reply-клавиатура → Settings
3. Проверить back из языка: Settings → Language → Назад → Settings (не Main Menu!)
4. Проверить мультимодал: Main Menu → Мультимодальность → видны модальности в ReplyKeyboard
5. Проверить back из мультимодала: Main Menu → Мультимодальность → Назад → Main Menu
6. Проверить выбор провайдера: выбрать модальность → inline список провайдеров + ReplyKeyboard [Добавить провайдера] [Назад]
7. Проверить back из провайдеров: Назад → выбор модальности
8. Проверить выбор модели: тык провайдер → inline список моделей + ReplyKeyboard [Добавить модель] [Назад]
9. Проверить back из моделей: Назад → список провайдеров (не главная!)
10. Проверить «Добавить провайдера» из мультимодала: завершить FSM → вернуться в список провайдеров
11. Проверить «Добавить модель» из мультимодала: завершить FSM → вернуться в список моделей
