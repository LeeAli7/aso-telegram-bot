from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import asyncio
import logging
import time
import re

from database.models import Provider, Message as DbMessage, GroupSetting, User, BotResponse, Model, ModalityEndpoint
from keyboards.menus import main_menu, sessions_list_inline
from services.ai_client import send_message
from handlers.common import get_or_create_user, is_reasoning_enabled, is_savereasoning_enabled
from services.translations import tr
from services.session_service import (
    get_or_create_active_session,
    get_session_messages,
    auto_name_session,
    create_new_session,
)
from services.multimodal import (
    resolve_modality_endpoint, get_main_chat_model,
    check_main_provider_capability,
)
from aiogram.filters import StateFilter
from states.chat import ChatMode
from utils.name_detector import GroupMentionDetector

router = Router()
mention_detector = GroupMentionDetector()

# Флаги отмены генерации — Redis-backed с fallback на память
from services.redis_backed import RedisCancelFlags
_cancel_flags = RedisCancelFlags()
_log = logging.getLogger(__name__)

# Плейсхолдеры для защиты блоков при конвертации
_PLACEHOLDER_PATTERNS = [
    (re.compile(r'```(?:\w*\n)?[\s\S]*?```'), '@@CODEBLOCK@@'),
    (re.compile(r'`([^`]+)`'), '@@INLINECODE@@'),
    (re.compile(r'\$\$[\s\S]*?\$\$'), '@@MATHBLOCK@@'),
    (re.compile(r'\$[^\$\n]+\$'), '@@MATHINLINE@@'),
    (re.compile(r'\\\[[\s\S]*?\\\]'), '@@MATHBLOCK@@'),
    (re.compile(r'\\\([^\n]+\\\)'), '@@MATHINLINE@@'),
]

# Шаблоны для конвертации Markdown → HTML (только на границах слов)
_RE_BOLD = re.compile(r'(?<!\w)\*\*(?!\s)(.+?)(?<!\s)\*\*(?!\w)')
_RE_ITALIC = re.compile(r'(?<!\w)\*(?!\s)(.+?)(?<!\s)\*(?!\w)')
_RE_UNDERLINE = re.compile(r'(?<!\w)__(?!\s)(.+?)(?<!\s)__(?!\w)')


def _escape_html(text: str) -> str:
    """Экранирует HTML-сущности."""
    text = text.replace('&', '&amp;')
    text = text.replace('<', '&lt;')
    text = text.replace('>', '&gt;')
    return text


# ═══════════════════════════════════════════════════════════════
# Конвертация LaTeX-формул в читаемый текст (Telegram не умеет LaTeX)
# ═══════════════════════════════════════════════════════════════

# LaTeX-команды → Unicode.  Паттерны с двойным слешем, чтобы re не ругалось
# (одинарный \\d, \\s, \\b, \\c и т.п. — это спецсимволы regex)
_LATEX_UNICODE = [
    # Операторы
    (r'\\times', '×'), (r'\\cdot', '·'), (r'\\div', '÷'), (r'\\pm', '±'),
    (r'\\mp', '∓'), (r'\\ast', '*'), (r'\\star', '⋆'),
    # Отношения
    (r'\\leq', '≤'), (r'\\ge', '≥'), (r'\\geq', '≥'), (r'\\le', '≤'),
    (r'\\neq', '≠'), (r'\\approx', '≈'), (r'\\equiv', '≡'),
    (r'\\sim', '∼'), (r'\\simeq', '≃'), (r'\\propto', '∝'),
    (r'\\ll', '≪'), (r'\\gg', '≫'), (r'\\to', '→'),
    (r'\\Rightarrow', '⇒'), (r'\\implies', '⇒'),
    (r'\\leftarrow', '←'), (r'\\Leftrightarrow', '⇔'),
    (r'\\colon', ':'),
    # Длинные стрелки
    (r'\\Longrightarrow', '⇒'), (r'\\Longleftarrow', '⇐'),
    (r'\\Longleftrightarrow', '⇔'),
    (r'\\longrightarrow', '→'), (r'\\longleftarrow', '←'),
    (r'\\longleftrightarrow', '↔'),
    (r'\\xrightarrow', '→'), (r'\\xleftarrow', '←'),
    (r'\\implies', '⇒'), (r'\\impliedby', '⇐'),
    (r'\\iff', '⇔'),
    # Греческие
    (r'\\alpha', 'α'), (r'\\beta', 'β'), (r'\\gamma', 'γ'), (r'\\delta', 'δ'),
    (r'\\epsilon', 'ε'), (r'\\varepsilon', 'ε'), (r'\\zeta', 'ζ'),
    (r'\\eta', 'η'), (r'\\theta', 'θ'), (r'\\vartheta', 'ϑ'),
    (r'\\iota', 'ι'), (r'\\kappa', 'κ'), (r'\\lambda', 'λ'),
    (r'\\mu', 'μ'), (r'\\nu', 'ν'), (r'\\xi', 'ξ'), (r'\\pi', 'π'),
    (r'\\varpi', 'ϖ'), (r'\\rho', 'ρ'), (r'\\varrho', 'ϱ'),
    (r'\\sigma', 'σ'), (r'\\varsigma', 'ς'), (r'\\tau', 'τ'),
    (r'\\upsilon', 'υ'), (r'\\phi', 'φ'), (r'\\varphi', 'φ'),
    (r'\\chi', 'χ'), (r'\\psi', 'ψ'), (r'\\omega', 'ω'),
    (r'\\Gamma', 'Γ'), (r'\\Delta', 'Δ'), (r'\\Theta', 'Θ'),
    (r'\\Lambda', 'Λ'), (r'\\Xi', 'Ξ'), (r'\\Pi', 'Π'),
    (r'\\Sigma', 'Σ'), (r'\\Upsilon', 'ϒ'), (r'\\Phi', 'Φ'),
    (r'\\Psi', 'Ψ'), (r'\\Omega', 'Ω'),
    # Специальные
    (r'\\infty', '∞'), (r'\\partial', '∂'), (r'\\nabla', '∇'),
    (r'\\degree', '°'), (r'\\circ', '°'), (r'\\angle', '∠'),
    (r'\\triangle', ''), (r'\\square', '□'),
    (r'\\ldots', '…'), (r'\\cdots', '…'), (r'\\dots', '…'),
    (r'\\vdots', '⋮'), (r'\\ddots', '⋱'), (r'\\sum', 'Σ'), (r'\\prod', 'Π'),
    (r'\\int', '∫'), (r'\\oint', '∮'),
    (r'\\forall', '∀'), (r'\\exists', '∃'), (r'\\in', '∈'),
    (r'\\notin', '∉'), (r'\\subset', '⊂'), (r'\\supset', '⊃'),
    (r'\\subseteq', '⊆'), (r'\\supseteq', '⊇'), (r'\\cap', '∩'),
    (r'\\cup', '∪'), (r'\\emptyset', '∅'), (r'\\varnothing', '∅'),
    # Стрелки
    (r'\\uparrow', '↑'), (r'\\downarrow', '↓'), (r'\\mapsto', '↦'),
    # Разное
    (r'\\langle', '⟨'), (r'\\rangle', '⟩'), (r'\\|', '|'),
    (r'\\ell', 'ℓ'), (r'\\hbar', 'ℏ'),
    (r'\\Re', 'ℜ'), (r'\\Im', 'ℑ'), (r'\\wp', '℘'),
    (r'\\colon', ':'),
]

# Строки, которые должны обработаться ДО Unicode-замен
_LATEX_REPLACE_SIMPLE = [
    (r'\\{', '{'), (r'\\}', '}'),  # braces
    (r'\\_', '_'), (r'\\^', '^'),  # sub/superscript escapes
    (r'\\#', '#'), (r'\\%', '%'),  # other escapes
    (r'\\&', '&'),
]


def _render_math(text: str) -> str:
    """Превращает LaTeX-формулу в читаемый plain-текст для Telegram."""
    if not text:
        return text

    result = text

    # 1. Снимаем block-делимитеры: $$...$$  \[...\]  \(...\)  $...$
    result = re.sub(r'\$\$(.+?)\$\$', r'\1', result, flags=re.DOTALL)
    result = re.sub(r'\\\[(.+?)\\\]', r'\1', result, flags=re.DOTALL)
    result = re.sub(r'\\\((.+?)\\\)', r'\1', result)
    result = re.sub(r'\$(.+?)\$', r'\1', result)

    # 2. \boxed{...} → 【...】
    def _unbox(m):
        inner = m.group(1)
        # Рекурсивно убираем вложенные \boxed
        inner = re.sub(r'\\boxed\s*\{(.+?)\}', _unbox, inner)
        return f'【{inner}】'
    result = re.sub(r'\\boxed\s*\{(.+?)\}', _unbox, result)

    # 3. \text{...} → просто содержание
    def _untext(m):
        inner = m.group(1)
        inner = re.sub(r'\\text\s*\{(.+?)\}', _untext, inner)
        return inner
    result = re.sub(r'\\text\s*\{(.+?)\}', _untext, result)

    # 4. \\frac{num}{den} → num/den (без скобок для простых выражений)
    def _frac_replace(m):
        num = m.group(1)
        den = m.group(2)
        if len(num) <= 3 and len(den) <= 3 and '(' not in num and '(' not in den:
            return f'{num}/{den}'
        return f'({num})/({den})'
    result = re.sub(r'\\frac\s*\{([^}]*)\}\s*\{([^}]*)\}', _frac_replace, result)

    # 5. \sqrt{...} → √(...)
    def _sqrt_replace(m):
        inner = m.group(1)
        return f'√({inner})'
    result = re.sub(r'\\sqrt\s*\{(.+?)\}', _sqrt_replace, result)

    # 6. \left( ... \right) → (...)
    result = re.sub(r'\\left\s*\(', '(', result)
    result = re.sub(r'\\right\s*\)', ')', result)
    result = re.sub(r'\\left\s*\[', '[', result)
    result = re.sub(r'\\right\s*\]', ']', result)
    result = re.sub(r'\\left\s*\{', '{', result)
    result = re.sub(r'\\right\s*\}', '}', result)

    # 7. Индексы: x^{...} → x^..., x_{...} → x_...
    # Сначала многосимвольные в фигурных скобках
    result = re.sub(r'\^\{([^}]+)\}', r'^\1', result)
    result = re.sub(r'_\{([^}]+)\}', r'_\1', result)

    # 8. Заменяем escape-последовательности \{ \} \_ \^ \# \% \&
    for pattern, replacement in _LATEX_REPLACE_SIMPLE:
        result = re.sub(pattern, replacement, result)

    # 9. Команды → Unicode (греческие буквы, операторы и т.д.)
    for pattern, replacement in _LATEX_UNICODE:
        result = re.sub(pattern + r'(?![a-zA-Z])', replacement, result)


    # 9a. Cтрелки с текстом: убираем хвост {text} после \xrightarrow
    def _strip_arrow_arg(m):
        return '→'
    result = re.sub(r'→\s*\{([^}]*)\}', _strip_arrow_arg, result)
    result = re.sub(r'←\s*\{([^}]*)\}', _strip_arrow_arg, result)
    result = re.sub(r'→\s*\[([^\]]*)\]\s*\{([^}]*)\}', _strip_arrow_arg, result)

    # 9b. \overset{above}{x} -> x(above)
    def _unoverset(m):
        return m.group(2) + '(' + m.group(1) + ')'
    result = re.sub(r'\\overset\s*\{(.+?)\}\s*\{(.+?)\}', _unoverset, result)
    def _ununderset(m):
        return m.group(2) + '(' + m.group(1) + ')'
    result = re.sub(r'\\\\underset\\s*\\{(.+?)\\}\\s*\\{(.+?)\\}', _ununderset, result)

    # 10. Стилевые команды: \tag{...} → (...), остальные (displaystyle, rm, it, bf, ...) → убираем команду
    # \tag{...} → (...)
    result = re.sub(r'\\\\tag\\s*\\{([^}]*)\\}', r'(\1)', result)
    # \qquad / \quad → пробелы
    result = re.sub(r'\\\\qquad', '  ', result)
    result = re.sub(r'\\\\quad', ' ', result)
    # Стилевые/декоративные команды с аргументом {…}: убираем имя, содержимое остаётся
    result = re.sub(r'\\\\(?:mathrm|mathbf|textbf|mathit|textit|textsf|texttt|textrm)'
                    r'\\s*\\{([^}]*)\\}',
                    r'\1', result)
    # Стилевые/декоративные команды БЕЗ аргумента (or with space/empty arg)
    result = re.sub(r'\\\\(?:displaystyle|textstyle|scriptstyle|rm|it|bf|sf|tt|sc'
                    r'|small|normalsize|large|Large|LARGE|huge|Huge'
                    r'|flushleft|flushright|center'
                    r'|mbox|hbox|vbox'
                    r'|hspace|vspace|medspace|thickspace|negthinspace'
                    r'|enspace|enskip|medskip|bigskip|smallskip'
                    r'|raggedright|raggedleft'
                    r'|color|textcolor|pagebreak|newpage|linebreak|par'
                    r')'
                    r'(?:\\s*\\{[^}]*\\})?',
                    '', result)

    # 11. Убираем оставшиеся обратные слеши команд (одиночные команды без аргументов)
    result = re.sub(r'\\\\([a-zA-Z]+)', r'\1', result)

    # 12. Убираем пустые фигурные скобки {}
    result = result.replace('{}', '')

    # 12. Конвертируем _цифры → юникод-индексы (CO_3 → CO₃)
    _SUB = str.maketrans('0123456789', '₀₁₂₃₄₅₆₇₈₉')
    _SUP = str.maketrans('0123456789', '⁰¹²³⁴⁵⁶⁷⁸⁹')
    # _{} (braced) first: C_{12}H_{22}O_{11}
    result = re.sub(r'_\{(\d+)\}', lambda m: m.group(1).translate(_SUB), result)
    # _digits (non-greedy): CO_3 → CO₃, CO_32- → CO₃²⁻
    result = re.sub(r'_(\d+?)', lambda m: m.group(1).translate(_SUB), result)
    # 13. Конвертируем ^цифры → юникод-верхние индексы (Ca^{2+} → Ca²⁺)
    # ^{...} first (handles ^{3+}, ^{2-} etc.)
    result = re.sub(r'\^\{([^}]*)\}', lambda m: 
        m.group(1).translate(_SUP).replace('+', '⁺').replace('-', '⁻'), result)
    # ^digits
    result = re.sub(r'\^(\d+)', lambda m: m.group(1).translate(_SUP), result)
    # Заряды
    result = re.sub(r'\^([+-])', lambda m: {'+':'⁺','-':'⁻'}[m.group(1)], result)
    result = re.sub(r'(?<=[₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹])\+', '⁺', result)
    result = re.sub(r'(?<=[₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹])-', '⁻', result)
    result = re.sub(r'(?<=[A-Za-z])\+(?=\s|$|\))', '⁺', result)
    result = re.sub(r'(?<=[A-Za-z])-(?=\s|$|\))', '⁻', result)
    result = re.sub(r'(\d+)([+-])(?=\s|$|\))', lambda m: m.group(1).translate(_SUP) + {'+':'⁺','-':'⁻'}[m.group(2)], result)
    # 14. Экранируем HTML-сущности (на случай < > & внутри формулы)
    return _escape_html(result)


def markdown_to_html(text: str) -> str:
    """Безопасная конвертация Markdown → HTML с защитой кода и формул."""
    if not text:
        return text

    # ── Шаг 1: защищаем уязвимые блоки ──
    saved: list[tuple[str, str]] = []
    for i, (pattern, tag) in enumerate(_PLACEHOLDER_PATTERNS):
        while True:
            m = pattern.search(text)
            if not m:
                break
            key = f'{tag}{len(saved)}__'
            saved.append((key, m.group(0)))
            text = text[:m.start()] + key + text[m.end():]

    # ── Шаг 2: экранируем HTML в оставшемся тексте ──
    text = _escape_html(text)

    # ── Шаг 3: Markdown → HTML (только на границах слов) ──
    text = _RE_BOLD.sub(r'<b>\1</b>', text)
    text = _RE_ITALIC.sub(r'<i>\1</i>', text)
    text = _RE_UNDERLINE.sub(r'<u>\1</u>', text)

    # ── Шаг 4: восстанавливаем защищённые блоки ──
    for key, original in saved:
        if '@@INLINECODE@@' in key:
            inner = original[1:-1]  # обрезаем `
            inner = _escape_html(inner)
            original = f'<code>{inner}</code>'
        elif '@@CODEBLOCK@@' in key:
            inner = original.strip('`')
            nl = inner.find('\n')
            if nl > 0:
                code_body = inner[nl + 1:]
            else:
                code_body = inner
            code_body = _escape_html(code_body)
            original = f'<pre><code>{code_body}</code></pre>'
        elif '@@MATHBLOCK@@' in key or '@@MATHINLINE@@' in key:
            original = _render_math(original)
        text = text.replace(key, original)

    # ── Шаг 5: зачистка оставшегося Markdown-мусора ──
    # Заголовки #### / ### / ## / # → жирный
    text = re.sub(r'^#{1,6}\s+(.+)$', r'<b>\1</b>', text, flags=re.MULTILINE)
    # Строки-разделители --- → удалить
    text = re.sub(r'^---+$', '', text, flags=re.MULTILINE)
    # Markdown-таблицы → HTML (<table bordered>, Bot API 10.1+)
    text = _convert_markdown_tables(text)
    # Схлопнуть 2+ пустых строк → 1
    text = re.sub(r'\n{2,}', '\n\n', text)
    text = text.strip()

    # ── Шаг 5.5: чистка мусорных | в формулах ──
    # AI генерирует |_|, |3|, )|, |( и т.д. как мусор в формулах
    # (например CO|_|3| вместо CO₃ или CO_3)
    # Защищаем | возле HTML-угловых скобок (внутри тегов <td>, <tr> и т.д.)
    text = text.replace('|_|', '_')          # CO|_|3 → CO_3
    text = re.sub(r'\|(\d+)\|', r'\1', text)  # |3| → 3
    text = re.sub(r'\)\|', ')', text)         # )| → )
    text = re.sub(r'\|\(', '(', text)         # |( → (
    text = re.sub(r'\(\|', '(', text)         # (| → (
    text = re.sub(r'\|\)', ')', text)         # |) → )
    text = re.sub(r'\|{2,}', '', text)        # ||| → ''
    # | рядом с не-буквами (цифры, _, скобки) → удаляем
    # НО не трогаем | рядом с <> (HTML-теги) и не трогаем | между буквами (|x|)
    text = re.sub(r'\|(?=[^a-zA-Z\s<>|])', '', text)   # | перед не-буквой, не-пробелом, не <>
    text = re.sub(r'(?<=[^a-zA-Z\s<>|])\|', '', text)  # | после не-буквы, не-пробела, не <>
    # | перед HTML-тегами — только если это одиночная | (не часть |x|)

    # Конвертируем LaTeX-стиль _цифры → юникод-индексы (CO_3 → CO₃)
    _SUB = str.maketrans('0123456789', '₀₁₂₃₄₅₆₇₈₉')
    _SUP = str.maketrans('0123456789', '⁰¹²³⁴⁵⁶⁷⁸⁹')
    text = re.sub(r'_(\d+)', lambda m: m.group(1).translate(_SUB), text)
    # Конвертируем ^цифры → юникод-верхние индексы (Ca^{2+} → Ca²⁺)
    text = re.sub(r'\^(\d+)', lambda m: m.group(1).translate(_SUP), text)
    # Остатки ^{...} → вытаскиваем цифры (Ca^{2+} → Ca²⁺)
    text = re.sub(r'\^\{(\d+)\}', lambda m: m.group(1).translate(_SUP), text)
    text = re.sub(r'_\{(\d+)\}', lambda m: m.group(1).translate(_SUB), text)
    # Заряды ионов: 2- → ²⁻, 3+ → ³⁺, ^+ → ⁺, ^- → ⁻
    text = re.sub(r'\^([+-])', lambda m: {'+':'⁺','-':'⁻'}[m.group(1)], text)
    text = re.sub(r'(?<=[₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹])\+', '⁺', text)
    text = re.sub(r'(?<=[₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹])-', '⁻', text)
    text = re.sub(r'(?<=[A-Za-z])\+(?=\s|$|\))', '⁺', text)
    text = re.sub(r'(?<=[A-Za-z])-(?=\s|$|\))', '⁻', text)
    text = re.sub(r'(\d+)([+-])(?=\s|$|\))', lambda m: m.group(1).translate(_SUP) + {'+':'⁺','-':'⁻'}[m.group(2)], text)

    # ── Шаг 6: финальная зачистка LaTeX ──
    text = re.sub(r'\\([a-zA-Z]+)', r'\1', text)
    text = text.replace('{}', '')
    text = re.sub(r'  +', ' ', text)
    text = re.sub(r'\n ', '\n', text)
    text = re.sub(r"\\\,", "", text)
    text = re.sub(r"\\\;", "", text)
    text = re.sub(r"\\ ", " ", text)
    text = text.replace('\u2225', '|')                 # ∥ (parallel) -> |

    # Plain-text LaTeX-like words -> Unicode
    text = re.sub(r"\brightarrow\b", "→", text)
    text = re.sub(r"\bleftarrow\b", "←", text)
    text = re.sub(r"\bRightarrow\b", "⇒", text)
    text = re.sub(r"\bLeftarrow\b", "⇐", text)
    text = re.sub(r"\bLeftrightarrow\b", "↔", text)
    text = re.sub(r"\blongrightarrow\b", "→", text)
    text = re.sub(r"\blongleftarrow\b", "←", text)
    return text


def _strip_tables(html: str) -> str:
    """Удаляет <table>...</table> из HTML (не поддерживается в sendMessage)."""
    return re.sub(r'<table[^>]*>.*?</table>', '', html, flags=re.DOTALL)


def _convert_markdown_tables(text: str) -> str:
    """Конвертирует Markdown-таблицы в HTML-теги <table bordered> (Bot API 10.1+).
    Таблица конвертируется ТОЛЬКО если есть separator-строка (--- между колонками).
    Это предотвращает ложное срабатывание на математические формулы с |.
    
    ВАЖНО: split('|') НЕ ИСПОЛЬЗУЕТСЯ для данных — вместо этого умный разбор:
    | считается разделителем колонок ТОЛЬКО если вокруг него пробелы.
    | внутри формул (|x|, |ψ⟩, |A ∩ B|) НЕ имеют пробелов вокруг → не режут колонки.
    """
    lines = text.split('\n')
    result = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith('|') and stripped.endswith('|'):
            table_lines = [line]
            i += 1
            while i < len(lines) and lines[i].strip().startswith('|') and lines[i].strip().endswith('|'):
                table_lines.append(lines[i])
                i += 1
            if len(table_lines) >= 2:
                # Требуем separator-строку: все колонки содержат только - : и пробелы
                has_separator = False
                col_count = 0
                for tline in table_lines:
                    raw = tline.strip().strip('|')
                    # Для separator-строки используем простой split (в ней нет формул с |)
                    cells = raw.split('|')
                    if all(set(c.strip()) <= set('- :') for c in cells):
                        has_separator = True
                        col_count = len(cells)
                        break

                if has_separator:
                    data_rows = []
                    for tline in table_lines:
                        raw = tline.strip().strip('|')
                        # Для separator-строки используем простой split (в ней нет формул с |)
                        if all(set(c.strip()) <= set('- :') for c in raw.split('|')):
                            continue  # separator row
                        # Для данных — умный разбор (формулы с | внутри ячеек)
                        cells = _split_table_row(raw)
                        row_cells = ''.join(f'<td>{_escape_html(c.strip())}</td>' for c in cells)
                        data_rows.append(f'<tr>{row_cells}</tr>')
                    if data_rows:
                        result.append(f'<table bordered>{"".join(data_rows)}</table>')
                    continue
        result.append(line)
        i += 1
    return '\n'.join(result)


def _split_table_row(raw: str) -> list[str]:
    """Умный разбор строки таблицы на ячейки.
    
    | считается разделителем колонок, ТОЛЬКО если вокруг него пробелы.
    | внутри формул (|x|, |ψ⟩, |A ∩ B|) не имеют пробелов → не режут ячейки.
    
    Примеры:
      ' |x| | модуль x '        → ['|x|', 'модуль x']
      ' test | y = |x| + 1 '    → ['test', 'y = |x| + 1']
      'A | B | C'               → ['A', 'B', 'C']
    """
    pipe_positions = [i for i, ch in enumerate(raw) if ch == '|']
    # | — разделитель если вокруг пробелы или границы строки
    separators = []
    for pos in pipe_positions:
        prev_ch = raw[pos - 1] if pos > 0 else ' '
        next_ch = raw[pos + 1] if pos < len(raw) - 1 else ' '
        if (prev_ch == ' ' and next_ch == ' ') or \
           (prev_ch == ' ' and next_ch == '') or \
           (prev_ch == '' and next_ch == ' '):
            separators.append(pos)

    cells = []
    start = 0
    for sep_pos in separators:
        cells.append(raw[start:sep_pos].strip())
        start = sep_pos + 1
    cells.append(raw[start:].strip())
    # Чистим непарные | в ячейках (t_max| → t_max, |x| остаётся)
    for i in range(len(cells)):
        c = cells[i]
        pipes = c.count('|')
        if pipes % 2 == 1:  # нечётное количество → одна | лишняя
            if c.endswith('|') and not c.startswith('|'):
                c = c[:-1].strip()  # удаляем висящую | в конце
            elif c.startswith('|') and not c.endswith('|'):
                c = c[1:].strip()  # удаляем висящую | в начале
        cells[i] = c
    return cells


async def get_active_provider(session: AsyncSession, user_id: int) -> Provider | None:
    # Сначала ищем собственного провайдера пользователя
    result = await session.execute(
        select(Provider).where(
            Provider.user_id == user_id,
            Provider.is_active == True
        )
    )
    provider = result.scalar_one_or_none()
    if provider:
        return provider
    # Если нет — проверяем активный системный провайдер
    result = await session.execute(
        select(Provider).where(
            Provider.is_system == True,
            Provider.is_active == True
        )
    )
    return result.scalar_one_or_none()


async def get_history(
    session: AsyncSession, user_id: int, provider_id: int, 
    limit: int, chat_type: str = "dm", chat_id: int = None
) -> list[DbMessage]:
    """Получить историю из АКТИВНОЙ сессии для (user, provider)."""
    chat_session = await get_or_create_active_session(session, user_id, provider_id)
    all_msgs = await get_session_messages(session, chat_session.id)
    # Для групповых чатов фильтруем по chat_id
    if chat_type == "group" and chat_id:
        all_msgs = [m for m in all_msgs if m.chat_id == chat_id]
    return all_msgs[-limit:] if len(all_msgs) > limit else all_msgs


async def save_messages(
    session: AsyncSession,
    user_id: int,
    provider_id: int,
    user_text: str,
    assistant_text: str,
    chat_type: str = "dm",
    chat_id: int = None,
    session_id: int = None,
):
    # Если session_id не указан — определяем активную сессию
    if session_id is None:
        try:
            chat_session = await get_or_create_active_session(session, user_id, provider_id)
            session_id = chat_session.id
        except Exception:
            pass

    # Сохраняем сообщение пользователя
    user_message = DbMessage(
        user_id=user_id,
        provider_id=provider_id,
        chat_type=chat_type,
        chat_id=chat_id,
        session_id=session_id,
        role="user",
        content=user_text,
    )
    session.add(user_message)
    
    # Сохраняем ответ ассистента
    assistant_message = DbMessage(
        user_id=user_id,
        provider_id=provider_id,
        chat_type=chat_type,
        chat_id=chat_id,
        session_id=session_id,
        role="assistant",
        content=assistant_text,
    )
    session.add(assistant_message)
    await session.commit()


def clean_think_tags(text: str) -> str:
    """Удаляет <think>...</think> блоки из текста (Qwen-style reasoning)."""
    import re as _re
    return _re.sub(r'<think>.*?</think>', '', text, flags=_re.DOTALL).strip()


def split_text(text: str, max_len: int = 4096) -> list[str]:
    if len(text) <= max_len:
        return [text]
    parts = []
    while text:
        parts.append(text[:max_len])
        text = text[max_len:]
    return parts


def _truncate_html_safe(html_text: str, max_len: int) -> str:
    """Обрезает HTML-текст до max_len не разрывая теги и сущности."""
    if len(html_text) <= max_len:
        return html_text
    # Ищем безопасную точку: последний '<' или '&' перед max_len
    cut = max_len
    for ch in ('<', '&'):
        pos = html_text.rfind(ch, 0, max_len)
        if pos >= 0 and pos > cut - 100:
            cut = pos
    truncated = html_text[:cut]
    # Убираем незавершённый тег/сущность на конце
    truncated = re.sub(r'<[^>]*$', '', truncated)
    truncated = re.sub(r'&[a-zA-Z0-9#]*$', '', truncated)
    # Закрываем незакрытые теги
    stack = []
    for match in re.finditer(r'<(/?)(\w+)[^>]*>', truncated):
        if match.group(1) == '/':
            if stack and stack[-1] == match.group(2):
                stack.pop()
        else:
            tag = match.group(2)
            if tag not in ('br', 'hr', 'img', 'input', 'meta', 'link'):
                stack.append(tag)
    for tag in reversed(stack):
        truncated += f'</{tag}>'
    return truncated


async def async_send_chunks(message: Message, text: str, delay: float = 0.4, **kwargs):
    """Отправляет длинный текст чанками с задержкой (анти-флуд).
    Первый чанк — HTML, остальные — plain text (безопасно при разрыве тегов)."""
    chunks = split_text(text)
    last_msg = None
    for i, chunk in enumerate(chunks):
        if i > 0:
            await asyncio.sleep(delay)
        if i == 0 and kwargs.get('parse_mode') == 'HTML':
            safe = _truncate_html_safe(chunk, 4000)
            last_msg = await message.answer(safe, **kwargs)
        elif i > 0 and kwargs.get('parse_mode') == 'HTML':
            # Остальные чанки — plain text
            last_msg = await message.answer(chunk)
        else:
            last_msg = await message.answer(chunk, **kwargs)
    return last_msg


def _thinking_frames(lang: str) -> list[str]:
    base = tr(lang, "thinking")  # e.g. " <i>Thinking...</i>"
    root = base.replace("...</i>", "").replace("..</i>", "").replace(".</i>", "").replace("</i>", "")
    return [
        f"{root}</i>",
        f"{root}.</i>",
        f"{root}..</i>",
        f"{root}...</i>",
    ]


async def _thinking_animation(status_msg, cancel_event, lang: str = "ru"):
    """Анимация думания: точки + таймер + статус typing."""
    frames = _thinking_frames(lang)
    from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
    start = time.monotonic()
    frame = 0
    typing_counter = 0
    while not cancel_event.is_set():
        elapsed = int(time.monotonic() - start)
        dot_count = frame % 4
        text = frames[dot_count]
        
        if elapsed >= 5:
            txt = f"{elapsed}с"
            if elapsed >= 60:
                txt = f"{elapsed // 60}м{elapsed % 60}с"
            text = text.replace("</i>", f"</i> {txt}")
        
        try:
            await status_msg.edit_text(text, parse_mode="HTML")
        except (TelegramBadRequest, TelegramRetryAfter):
            pass
        
        # Native typing indicator every 4 seconds (Telegram resets it every ~5 sec)
        typing_counter += 1
        if typing_counter % 8 == 0:  # every ~5.6 sec
            try:
                await status_msg.bot.send_chat_action(status_msg.chat.id, "typing")
            except:
                pass
        
        await asyncio.sleep(0.7)
        frame += 1



async def stream_and_display(
    message: Message,
    stream_gen,
    show_reasoning: bool = True,
    save_reasoning: bool = False,
    lang: str = "ru",
) -> tuple[str, Message | None]:
    """
    Принимает async-генератор (content, reasoning), стримит через sendMessageDraft.
    В приватных чатах: sendMessageDraft (плавно, без "изменено") + sendRichMessage (финал).
    В группах: старый метод через editMessageText.
    Если show_reasoning=True и есть «мысли» — показывает их в стриме.
    save_reasoning=True — сохраняет размышления в тексте ответа.
    Возвращает (полный_текст, финальное_сообщение).
    """
    from aiogram.exceptions import TelegramRetryAfter, TelegramBadRequest
    from aiogram.types.input_rich_message import InputRichMessage
    import time as _time

    bot = message.bot
    chat_id = message.chat.id
    is_private = message.chat.type == 'private'

    # Для групп/каналов — старый fallback
    if not is_private:
        return await _stream_legacy(message, stream_gen, show_reasoning, save_reasoning, lang)

    # Уникальный draft_id для sendMessageDraft
    draft_id = int(_time.monotonic() * 10000) % (2**31 - 1)
    if draft_id == 0:
        draft_id = 1

    full_text = ""
    full_thoughts = ""
    reasoning_done = False
    in_think_tag = False  # внутри <think>...</think> тега (Qwen-style)
    _think_partial = ""  # буфер для разорванных <think>/</think> между SSE-чанками
    thinking_draft_shown = False  # показывали ли blockquote с размышлениями в draft
    last_update = _time.monotonic()
    last_typing = _time.monotonic()
    UPDATE_INTERVAL = 0.3
    TYPING_INTERVAL = 4.0
    draft_alive = True

    # Отправляем начальный черновик (пустой текст = "Thinking...")
    try:
        await bot.send_message_draft(chat_id=chat_id, draft_id=draft_id, text="")
    except Exception:
        pass

    async def _update_draft(text: str, **kwargs) -> bool:
        """Update draft if alive. No promotion — всё в одно сообщение в конце."""
        nonlocal draft_alive
        if draft_alive:
            try:
                await bot.send_message_draft(chat_id=chat_id, draft_id=draft_id, text=text, **kwargs)
                return True
            except Exception:
                # Draft умер (Telegram сам удалил) — не создаём запасное сообщение
                draft_alive = False
                return False
        return False

    try:
        async for content_chunk, reasoning_chunk in stream_gen:
            if await _cancel_flags.check_and_clear(message.from_user.id):
                return full_text, None

            # Periodic typing indicator (чтобы пользователь видел, что бот работает)
            now_t = _time.monotonic()
            if now_t - last_typing >= TYPING_INTERVAL:
                try:
                    await bot.send_chat_action(chat_id, "typing")
                except Exception:
                    pass
                last_typing = now_t

            # Всегда захватываем reasoning_content, даже если он пришёл вместе с контентом
            if reasoning_chunk and not reasoning_done:
                full_thoughts += reasoning_chunk

            # Phase 1: только reasoning_content, контента ещё нет — обновляем draft
            if reasoning_chunk and not content_chunk and not reasoning_done:
                if show_reasoning:
                    now = _time.monotonic()
                    if now - last_update < UPDATE_INTERVAL:
                        continue
                    display = f"<blockquote>{_escape_html(full_thoughts.strip())}</blockquote>"
                    await _update_draft(display[:4000], parse_mode="HTML")
                    last_update = now
                continue

            chunk = content_chunk or ''
            if not chunk:
                continue

            # Phase 2: первый контент — финализируем фазу размышлений
            if not reasoning_done:
                reasoning_done = True
                if show_reasoning and full_thoughts.strip():
                    display = f"<blockquote>{_escape_html(full_thoughts.strip())}</blockquote>"
                    await _update_draft(display[:4000], parse_mode="HTML")
                else:
                    # Очищаем draft для контента
                    await _update_draft("")

            # Phase 3: умное накопление контента с обработкой <think> тегов
            # Qwen/Groq кладут размышления в content с тегами <think>...</think>
            # Используем _think_partial буфер для случая, когда тег разорван между SSE-чанками
            to_process = _think_partial + chunk
            _think_partial = ""

            while to_process:
                if not in_think_tag:
                    tag_start = to_process.find('<think>')
                    if tag_start >= 0:
                        # Текст до <think> — обычный контент
                        full_text += to_process[:tag_start]
                        to_process = to_process[tag_start + 7:]  # скипаем <think>
                        in_think_tag = True
                        continue

                    # Нет полного тега — проверяем, не разорван ли он на границе
                    # Оставляем последние 6 символов в буфере на случай <think>
                    if len(to_process) >= 6:
                        # 6+ символов — точно не partial от <think> (который 6 символов)
                        full_text += to_process[:-6]
                        _think_partial = to_process[-6:]
                    elif len(to_process) >= 5 and to_process.startswith(('<thin', '<thi', '<th', '<t', '<')):
                        # Может быть началом <think>? Сохраняем весь short chunk в буфер
                        _think_partial = to_process
                    elif len(to_process) >= 5:
                        full_text += to_process
                    else:
                        # < 5 символов — копим в буфер до следующего чанка
                        _think_partial = to_process
                    to_process = ""
                else:
                    tag_end = to_process.find('</think>')
                    if tag_end >= 0:
                        full_thoughts += to_process[:tag_end]
                        to_process = to_process[tag_end + 8:]  # скипаем </think>
                        in_think_tag = False
                        # Показываем завершённый блок размышлений
                        if show_reasoning and full_thoughts.strip():
                            display = f"<blockquote>{_escape_html(full_thoughts.strip())}</blockquote>"
                            await _update_draft(display[:4000], parse_mode="HTML")
                            last_update = _time.monotonic()
                        continue

                    # </think> ещё не пришёл — проверяем partial на границе
                    if len(to_process) >= 7:
                        full_thoughts += to_process[:-7]
                        _think_partial = to_process[-7:]
                    elif len(to_process) >= 6 and to_process.startswith(('</thin', '</thi', '</th', '</t', '</', '<')):
                        _think_partial = to_process
                    elif len(to_process) >= 6:
                        full_thoughts += to_process
                    else:
                        _think_partial = to_process
                    to_process = ""

            # Update draft periodically with current content
            now = _time.monotonic()
            if now - last_update < UPDATE_INTERVAL:
                continue
            display = _escape_html(full_text.strip())[:4000]
            await _update_draft(display, parse_mode="HTML")
            last_update = now

    except Exception as e:
        return tr(lang, "error", error=e), None

    main_text = full_text.strip()

    # Fallback: <think> теги, которые могли проскочить mid-stream
    if '<think>' in main_text:
        import re as _re
        think_match = _re.search(r'<think>(.*?)</think>', main_text, _re.DOTALL)
        if think_match:
            extracted = think_match.group(1).strip()
            main_text = _re.sub(r'<think>.*?</think>', '', main_text, flags=_re.DOTALL).strip()

            if save_reasoning and extracted and not full_thoughts.strip():
                full_thoughts = extracted
            elif show_reasoning and extracted:
                # Show as blockquote in draft
                display = f"<blockquote>{_escape_html(extracted)}</blockquote>"
                await _update_draft(display[:4000], parse_mode="HTML")

    # Логируем сырой ответ AI для отладки
    _log.info(f"AI raw reply (first 200): {(full_text or full_thoughts)[:200]}")

    # Если full_text пуст — значит модель положила ВСЁ в <think> теги (Qwen).
    # Используем full_thoughts как основной текст, а в блокнот выводить нечего.
    if not main_text and full_thoughts.strip():
        main_text = full_thoughts.strip()
        full_thoughts = ""

    # Собираем финальный HTML
    if not main_text and not full_thoughts.strip():
        return tr(lang, "empty_response"), None

    html_reply = markdown_to_html(main_text) if main_text else ""

    # Показываем размышления в blockquote в финале — при save_reasoning (независимо от show_reasoning)
    # При show_reasoning=true + save_reasoning=false: показывали в draft, но в финале нет
    if full_thoughts.strip() and save_reasoning:
        reasoning_html = markdown_to_html(full_thoughts.strip())
        reasoning_html = reasoning_html.replace('\n', '<br>')
        reasoning_block = f"<blockquote>{reasoning_html}</blockquote>"
        if html_reply:
            html_reply = reasoning_block + "\n\n" + html_reply
        else:
            html_reply = reasoning_block
    elif show_reasoning and full_thoughts.strip() and not html_reply and not save_reasoning:
        # Нет контента, только мысли — показываем как blockquote в любом случае
        _log.info(f"Thoughts-only response: {full_thoughts.strip()[:200]}")
        reasoning_html = markdown_to_html(full_thoughts.strip())
        reasoning_html = reasoning_html.replace('\n', '<br>')
        return f"<blockquote>{reasoning_html}</blockquote>", None

    # sendRichMessage НЕ рендерит \n как переносы, заменяем на <br>
    # Это безопасно — html_reply уже содержит только HTML-теги после markdown_to_html
    if html_reply:
        html_reply = html_reply.replace('\n', '<br>')

    # Анти-дёрганье: показываем в draft то же, что отправится в rich message
    if draft_alive:
        try:
            preview = _truncate_html_safe(html_reply, 4000)
            await bot.send_message_draft(chat_id=chat_id, draft_id=draft_id, text=preview, parse_mode="HTML")
        except Exception:
            pass

    try:
        final_msg = await bot.send_rich_message(
            chat_id=chat_id,
            rich_message=InputRichMessage(html=html_reply),
        )
        _log.info(f"sendRichMessage OK for user {message.from_user.id}, len={len(html_reply)}")
    except Exception as exc:
        _log.warning(f"sendRichMessage FAILED for user {message.from_user.id}: {exc}. Fallback to sendMessage")
        # Fallback на обычный sendMessage — убираем таблицы (не поддерживаются)
        safe_html = _strip_tables(html_reply)
        try:
            first_chunk = _truncate_html_safe(safe_html, 4000)
            final_msg = await message.answer(first_chunk, parse_mode="HTML")
            remaining = safe_html[len(first_chunk):]
            if remaining:
                final_msg = await async_send_chunks(message, remaining, delay=0.4, parse_mode="HTML")
        except Exception:
            final_msg = None

    return main_text, final_msg


async def _stream_legacy(
    message: Message,
    stream_gen,
    show_reasoning: bool = True,
    save_reasoning: bool = False,
    lang: str = "ru",
) -> tuple[str, Message | None]:
    """Старый метод стриминга через editMessageText (для групп/каналов)."""
    from aiogram.exceptions import TelegramRetryAfter, TelegramBadRequest

    status_msg = await message.answer(tr(lang, "thinking"), parse_mode="HTML")

    full_text = ""
    full_thoughts = ""
    last_update = time.monotonic()
    UPDATE_INTERVAL = 0.5
    reasoning_done = False
    in_think_tag = False  # внутри <think>...</think> (Qwen-style)
    _think_partial = ""  # буфер для разорванных тегов между SSE-чанками
    thinking_draft_shown = False
    response_msg = None
    last_text = None

    async def _safe_edit(msg, text, **kwargs):
        nonlocal last_text
        if text == last_text:
            return
        for _ in range(3):
            try:
                await msg.edit_text(text, **kwargs)
                last_text = text
                return
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after + 0.5)
            except TelegramBadRequest:
                return

    try:
        async for content_chunk, reasoning_chunk in stream_gen:
            if await _cancel_flags.check_and_clear(message.from_user.id):
                await _safe_edit(status_msg, tr(lang, "stopped"), parse_mode="HTML")
                return full_text, status_msg

            # Всегда захватываем reasoning_content, даже если он пришёл вместе с контентом
            if reasoning_chunk and not reasoning_done:
                full_thoughts += reasoning_chunk

            # Phase 1: только reasoning_content, контента ещё нет — обновляем draft
            if reasoning_chunk and not content_chunk and not reasoning_done:
                if not show_reasoning:
                    continue
                now = time.monotonic()
                if now - last_update < UPDATE_INTERVAL:
                    continue
                t = _escape_html(full_thoughts.strip())[:3700]
                display = tr(lang, "thinking_processing") + "\n<blockquote>" + t + "</blockquote>"
                await _safe_edit(status_msg, display[:4000], parse_mode="HTML")
                last_update = now
                continue

            chunk = content_chunk or ''
            if not chunk:
                continue

            if not reasoning_done:
                reasoning_done = True
                if show_reasoning and full_thoughts.strip():
                    t = _escape_html(full_thoughts.strip())[:3800]
                    await _safe_edit(status_msg,
                        tr(lang, "thinking_thoughts") + "\n<blockquote>" + t + "</blockquote>",
                        parse_mode="HTML")
                else:
                    await _safe_edit(status_msg, tr(lang, "done"), parse_mode="HTML")
                response_msg = await message.answer("\u258c", parse_mode="HTML")

            # Phase 3: умное накопление контента с обработкой <think> тегов
            to_process = _think_partial + chunk
            _think_partial = ""
            while to_process:
                if not in_think_tag:
                    tag_start = to_process.find('<think>')
                    if tag_start >= 0:
                        full_text += to_process[:tag_start]
                        to_process = to_process[tag_start + 7:]
                        in_think_tag = True
                        continue
                    if len(to_process) >= 6:
                        full_text += to_process[:-6]
                        _think_partial = to_process[-6:]
                    elif len(to_process) >= 5 and to_process.startswith(('<thin', '<thi', '<th', '<t', '<')):
                        _think_partial = to_process
                    elif len(to_process) >= 5:
                        full_text += to_process
                    else:
                        _think_partial = to_process
                    to_process = ""
                else:
                    tag_end = to_process.find('</think>')
                    if tag_end >= 0:
                        full_thoughts += to_process[:tag_end]
                        to_process = to_process[tag_end + 8:]
                        in_think_tag = False
                        if show_reasoning and full_thoughts.strip():
                            t = _escape_html(full_thoughts.strip())[:3700]
                            display = tr(lang, "thinking_thoughts") + "\n<blockquote>" + t + "</blockquote>"
                            await _safe_edit(status_msg, display[:4000], parse_mode="HTML")
                        continue
                    if len(to_process) >= 7:
                        full_thoughts += to_process[:-7]
                        _think_partial = to_process[-7:]
                    elif len(to_process) >= 6 and to_process.startswith(('</thin', '</thi', '</th', '</t', '</', '<')):
                        _think_partial = to_process
                    elif len(to_process) >= 6:
                        full_thoughts += to_process
                    else:
                        _think_partial = to_process
                    to_process = ""

            now = time.monotonic()
            if now - last_update < UPDATE_INTERVAL:
                continue
            if response_msg:
                display = _escape_html(full_text.strip())[:4000]
                await _safe_edit(response_msg, display, parse_mode="HTML")
            last_update = now

    except Exception as e:
        await _safe_edit(status_msg, tr(lang, "error", error=e), parse_mode="HTML")
        return tr(lang, "error", error=e), None

    main_text = full_text.strip()

    # Fallback: <think> теги, которые могли проскочить mid-stream
    if '<think>' in main_text:
        import re as _re
        think_match = _re.search(r'<think>(.*?)</think>', main_text, _re.DOTALL)
        if think_match:
            extracted = think_match.group(1).strip()
            main_text = _re.sub(r'<think>.*?</think>', '', main_text, flags=_re.DOTALL).strip()
            if save_reasoning and extracted and not full_thoughts.strip():
                full_thoughts = extracted
            elif show_reasoning and extracted:
                t = _escape_html(extracted)[:3700]
                display = tr(lang, "thinking_thoughts") + "\n<blockquote>" + t + "</blockquote>"
                await _safe_edit(status_msg, display[:4000], parse_mode="HTML")

    # Если full_text пуст — значит модель положила ВСЁ в <think> теги (Qwen).
    if not main_text and full_thoughts.strip():
        main_text = full_thoughts.strip()
        full_thoughts = ""

    # Собираем финальный HTML
    if not main_text and not full_thoughts.strip():
        await _safe_edit(status_msg, tr(lang, "empty_response"), parse_mode="HTML")
        return tr(lang, "empty_response"), None

    html_reply = markdown_to_html(main_text) if main_text else ""

    # Показываем размышления в blockquote в финале — при save_reasoning (независимо от show_reasoning)
    if full_thoughts.strip() and save_reasoning:
        reasoning_html = markdown_to_html(full_thoughts.strip())
        reasoning_html = reasoning_html.replace('\n', '<br>')
        reasoning_block = f"<blockquote>{reasoning_html}</blockquote>"
        if html_reply:
            html_reply = reasoning_block + "\n\n" + html_reply
        else:
            html_reply = reasoning_block
    elif show_reasoning and full_thoughts.strip() and not html_reply and not save_reasoning:
        reasoning_html = markdown_to_html(full_thoughts.strip())
        reasoning_html = reasoning_html.replace('\n', '<br>')
        display = tr(lang, "thinking_thoughts") + "\n<blockquote>" + reasoning_html + "</blockquote>"
        await _safe_edit(status_msg, display, parse_mode="HTML")
        return display, status_msg

    if html_reply:
        html_reply = html_reply.replace('\n', '<br>')

    if response_msg:
        first_chunk = _truncate_html_safe(_strip_tables(html_reply), 4000)
        try:
            await response_msg.edit_text(first_chunk, parse_mode="HTML")
        except:
            pass
        # Send remaining chunks beyond the 4000-char edit cap
        remaining = _strip_tables(html_reply)[len(first_chunk):]
        if remaining:
            try:
                await async_send_chunks(response_msg, remaining, delay=0.4, parse_mode="HTML")
            except Exception:
                pass
    return main_text, response_msg or status_msg


async def stream_and_send(
    message: Message,
    stream_gen,
    show_reasoning: bool = True,
    save_reasoning: bool = False,
    lang: str = "ru",
) -> tuple[str, Message | None]:
    """
    Стримит ответ, показывает live-обновления, затем отправляет остаток чанками.
    Возвращает (полный_текст, последнее_сообщение_бота) — всегда валидный message_id
    для BotResponse (даже для коротких ответов, где всё влезло в status_msg).
    """
    reply, status_msg = await stream_and_display(message, stream_gen, show_reasoning=show_reasoning, save_reasoning=save_reasoning, lang=lang)
    if reply.startswith("[!]"):
        return reply, None

    # При использовании sendRichMessage весь ответ уже отправлен.
    # Если status_msg (final_msg) есть — это финальное Rich Message.
    # Если нет — значит была ошибка или пустой ответ.
    if status_msg:
        return reply, status_msg

    # Fallback: отправляем остаток чанками (для legacy-режима или ошибок)
    html_reply = markdown_to_html(reply)
    safe_html = _strip_tables(html_reply)
    first_chunk = safe_html[:4000]
    remaining = safe_html[len(first_chunk):]
    if remaining:
        last_msg = await async_send_chunks(message, remaining, delay=0.4, parse_mode="HTML")
    else:
        last_msg = await message.answer(first_chunk, parse_mode="HTML")
    return reply, last_msg


async def send_non_streaming_reply(
    status_msg: Message,
    reply: str,
    parse_mode: str = "HTML",
) -> Message | None:
    """
    Для не-стриминговых ответов: редактирует статус-сообщение первым чанком,
    остальное отправляет чанками. Возвращает последнее сообщение бота.
    """
    from aiogram.exceptions import TelegramRetryAfter, TelegramBadRequest

    html_reply = markdown_to_html(reply)
    first_chunk = html_reply[:4000]
    remaining = html_reply[len(first_chunk):]

    # Редактируем статус в первое сообщение ответа
    for attempt in range(3):
        try:
            await status_msg.edit_text(_truncate_html_safe(first_chunk, 4000), parse_mode=parse_mode)
            break
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 0.5)
        except TelegramBadRequest:
            await status_msg.delete()
            return await message_safe_answer(status_msg, html_reply, parse_mode)

    if remaining:
        return await async_send_chunks(status_msg, remaining, delay=0.4, parse_mode=parse_mode)
    return status_msg


async def message_safe_answer(status_msg: Message, text: str, parse_mode: str) -> Message:
    """Отправляет текст новым сообщением, разбивая на чанки при необходимости."""
    chunks = split_text(text)
    last_msg = None
    for i, chunk in enumerate(chunks):
        if i > 0:
            await asyncio.sleep(0.4)
        last_msg = await status_msg.answer(chunk, parse_mode=parse_mode if i == 0 else None)
    return last_msg


def is_bot_mentioned(message: Message, bot_username: str | None) -> bool:
    """Проверяет, упомянут ли бот в сообщении."""
    if not bot_username or not message.entities or not message.text:
        return False
    for entity in message.entities:
        if entity.type == "mention":
            mention = message.text[entity.offset:entity.offset + entity.length]
            if mention.lower() == bot_username.lower():
                return True
    return False


async def should_respond_in_group(message: Message, session: AsyncSession, bot_username: str | None) -> tuple[bool, int | None]:
    """
    Проверяет, должен ли бот ответить в группе.
    Возвращает (should_respond, provider_owner_telegram_id).
    provider_owner_telegram_id:
      - число: использовать API этого пользователя
      - None: использовать API отправителя (sender)
    """
    chat = message.chat
    sender_tg_id = message.from_user.id if message.from_user else 0

    # ── Проверка: реплай на сообщение ЭТОГО бота? ──
    is_reply_to_bot = (
        message.reply_to_message
        and message.reply_to_message.from_user
        and message.reply_to_message.from_user.is_bot
        and bot_username is not None
        and (
            message.reply_to_message.from_user.username
            and f"@{message.reply_to_message.from_user.username}" == bot_username
        )
    )

    if is_reply_to_bot:
        replied_msg_id = message.reply_to_message.message_id
        # Ищем в BotResponse — чей API использовался для того ответа
        br_result = await session.execute(
            select(BotResponse).where(
                BotResponse.chat_id == chat.id,
                BotResponse.message_id == replied_msg_id,
            )
        )
        br = br_result.scalar_one_or_none()

        if br:
            # Нашли владельца API — проверяем его public_mode
            bp_result = await session.execute(
                select(User).where(User.id == br.user_id)
            )
            bp_user = bp_result.scalar_one_or_none()

            if bp_user:
                gs_result = await session.execute(
                    select(GroupSetting).where(
                        GroupSetting.group_id == chat.id,
                        GroupSetting.owner_id == bp_user.id,
                    )
                )
                gs = gs_result.scalar_one_or_none()

                if gs and gs.public_mode:
                    # Владелец разрешил — используем его API
                    return True, bp_user.telegram_id

        # Владелец не разрешил ИЛИ не нашли в BotResponse — пробуем API отправителя
        sender_user = await get_or_create_user(session, sender_tg_id, message.from_user.username)
        sp_result = await session.execute(
            select(Provider).where(Provider.user_id == sender_user.id, Provider.is_active == True)
        )
        if sp_result.scalar_one_or_none():
            return True, None  # используем API отправителя

        # У отправителя нет API — ищем любого с public=ON
        return True, await _find_public_user(session, chat.id)

    # ── Проверка: упоминание бота или имени? ──
    if is_bot_mentioned(message, bot_username) or mention_detector.should_respond(message):
        sender_user = await get_or_create_user(session, sender_tg_id, message.from_user.username)
        sp_result = await session.execute(
            select(Provider).where(Provider.user_id == sender_user.id, Provider.is_active == True)
        )
        if sp_result.scalar_one_or_none():
            return True, None  # API отправителя

        # У отправителя нет API — ищем любого с public=ON
        return True, await _find_public_user(session, chat.id)

    return False, None


async def _find_public_user(session: AsyncSession, group_id: int) -> int | None:
    """Находит первого пользователя с public_mode=ON в группе у которого есть активный провайдер."""
    gs_result = await session.execute(
        select(GroupSetting).where(
            GroupSetting.group_id == group_id,
            GroupSetting.public_mode == True,
        )
    )
    for gs in gs_result.scalars().all():
        owner_user = await session.get(User, gs.owner_id)
        if not owner_user:
            continue
        prov_result = await session.execute(
            select(Provider).where(Provider.user_id == owner_user.id, Provider.is_active == True)
        )
        if prov_result.scalar_one_or_none():
            return owner_user.telegram_id
    return None


# ──────────────────────────────────────
# /cancel — остановка генерации
# ──────────────────────────────────────

@router.message(Command("cancel"))
async def cancel_generation(message: Message):
    await _cancel_flags.set(message.from_user.id)
    await message.reply(" Stopping generation...")


# ──────────────────────────────────────
# /search — поиск в интернете
# ──────────────────────────────────────


@router.message(Command("search"))
async def cmd_web_search(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    lang = user.language or "ru"

    # Phase 1: Find web search endpoint
    search_model = await resolve_modality_endpoint(session, user.id, "web_search")
    if not search_model:
        main_cap = await check_main_provider_capability(session, user.id, "web_search")
        if main_cap:
            search_model = main_cap[1]
        else:
            await message.answer(
                tr(lang, "multimodal_not_supported",
                   modality=tr(lang, "modality_web_search"))
                + "\n\nНастрой отдельную модель в "
                "Настройки → Мультимодальность → Поиск в интернете.",
            )
            return

    query = message.text.removeprefix("/search").strip()
    if not query:
        await message.answer(
            " Укажи запрос после /search\n"
            "Например: <code>/search погода в Москве</code>",
            parse_mode="HTML",
        )
        return

    await message.bot.send_chat_action(message.chat.id, "typing")

    # Phase 2: Send query to main chat provider with search context
    main_chat = await get_main_chat_model(session, user.id)
    if not main_chat:
        await message.answer(tr(lang, "no_active_provider"))
        return
    main_provider, main_model = main_chat

    history = await get_history(session, user.id, main_provider.id, main_model.context_length)
    search_context = f"[Search via {search_model.provider.name}/{search_model.model_name}]\nQuery: {query}"
    stream_gen = send_message_stream(
        main_provider, history, search_context, model=main_model, lang=lang
    )
    reply, _ = await stream_and_send(
        message, stream_gen,
        show_reasoning=is_reasoning_enabled(user),
        save_reasoning=is_savereasoning_enabled(user),
        lang=lang,
    )

    if not reply.startswith("[!]"):
        await save_messages(
            session, user.id, main_provider.id,
            f"[Поиск] {query}", reply,
        )

@router.message(F.text.in_({"Чат", "Chat"}))
async def chat_enter(message: Message, session: AsyncSession, state: FSMContext):
    from states.chat import ChatMode
    from keyboards.menus import chat_menu
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    
    provider = await get_active_provider(session, user.id)
    if not provider:
        await message.answer(
            tr(user, "chat_no_provider"),
            reply_markup=main_menu(user.language)
        )
        return
    
    await state.set_state(ChatMode.active)
    await message.answer(
        tr(user, "chat_enter"),
        parse_mode="HTML",
        reply_markup=chat_menu(user.language)
    )


# --- Chat mode handlers ---

@router.message(StateFilter(ChatMode.active), F.text.in_({"Очистить историю", "Clear history"}))
async def chat_clear_history(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    provider = await get_active_provider(session, user.id)
    if provider:
        from sqlalchemy import delete as sql_delete
        from database.models import Message as DbMessage
        chat_session = await get_or_create_active_session(session, user.id, provider.id)
        await session.execute(
            sql_delete(DbMessage).where(
                DbMessage.session_id == chat_session.id
            )
        )
        await session.commit()
    from keyboards.menus import chat_menu
    await message.answer(tr(user, "history_cleared"), reply_markup=chat_menu(user.language))

@router.message(StateFilter(ChatMode.active), F.text.in_({"Новый чат", "New chat"}))
async def chat_new(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    provider = await get_active_provider(session, user.id)
    if provider:
        await create_new_session(session, user.id, provider.id)
    from keyboards.menus import chat_menu
    await message.answer(tr(user, "new_chat_started"), parse_mode="HTML", reply_markup=chat_menu(user.language))

@router.message(StateFilter(ChatMode.active), F.text.in_({"Сессии", "Sessions"}))
async def chat_show_sessions(message: Message, session: AsyncSession):
    """Показать список сессий из режима чата."""
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    provider = await get_active_provider(session, user.id)
    if not provider:
        await message.answer(tr(user, "provider_first"))
        return

    from services.session_service import get_user_sessions, get_or_create_active_session
    user_sessions, total_pages = await get_user_sessions(session, user.id, provider.id, page=1)
    if not user_sessions:
        await message.answer(tr(user, "no_sessions"), reply_markup=chat_menu(user.language))
        return

    active_session = await get_or_create_active_session(session, user.id, provider.id)
    await message.answer(
        tr(user, "sessions_title"),
        parse_mode="HTML",
        reply_markup=sessions_list_inline(user_sessions, active_id=active_session.id, page=1, total_pages=total_pages)
    )


@router.message(StateFilter(ChatMode.active), F.text.in_({"Главная", "Home"}))
async def chat_exit(message: Message, session: AsyncSession, state: FSMContext):
    from keyboards.menus import main_menu
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    await state.clear()
    await message.answer(tr(user, "main_menu"), reply_markup=main_menu(user.language))


@router.message(StateFilter(ChatMode.active), F.text.in_({"Сменить модель", "Switch model"}))
async def switch_model_in_chat(message: Message, session: AsyncSession):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    provider = await get_active_provider(session, user.id)
    if not provider:
        await message.answer(tr(user, "no_providers_yet"))
        return

    models_result = await session.execute(
        select(Model).where(
            Model.provider_id == provider.id,
            (Model.user_id == user.id) | (Model.is_system == True),
        ).order_by(Model.is_default.desc(), Model.id)
    )
    models = models_result.scalars().all()
    if not models:
        await message.answer(tr(user, "no_models_provider"))
        return

    # Filter out multimodal-only models
    from sqlalchemy import select as _select
    me_result = await session.execute(
        _select(ModalityEndpoint.model_id).where(
            ModalityEndpoint.user_id == user.id,
        )
    )
    modality_ids = {row[0] for row in me_result.fetchall()}
    models = [m for m in models if m.id not in modality_ids or m.is_default]

    from keyboards.menus import chat_models_switch_inline
    await message.answer(
        tr(user, "choose_model"),
        reply_markup=chat_models_switch_inline(models, provider.id, user.language or "ru", active_model_id=provider.active_model_id)
    )


@router.callback_query(F.data.startswith("chat_switch_model:"))
async def chat_select_model(callback: CallbackQuery, session: AsyncSession):
    from keyboards.menus import chat_menu
    await callback.answer()
    model_id = int(callback.data.split(":")[1])
    result = await session.execute(select(Model).where(Model.id == model_id))
    model = result.scalar_one_or_none()
    if not model:
        await callback.message.edit_text("Model not found.")
        return

    from sqlalchemy.orm import selectinload
    provider_result = await session.execute(
        select(Provider)
        .options(selectinload(Provider.user))
        .where(Provider.id == model.provider_id)
    )
    provider = provider_result.scalar_one_or_none()
    if not provider:
        await callback.message.edit_text("Provider not found.")
        return

    provider.active_model_id = model.id

    # Also update is_default flag so the model list shows asterisk correctly
    await session.execute(
        Model.__table__.update().where(
            Model.provider_id == model.provider_id,
            (Model.user_id == provider.user_id) | (Model.is_system == True),
        ).values(is_default=False)
    )
    model.is_default = True
    await session.commit()

    user_lang = provider.user.language if provider.user else "ru"
    await callback.message.edit_text(
        tr(provider.user, "model_switched", model=model.display_name) if provider.user
        else f" Model switched to <b>{model.display_name}</b>",
        parse_mode="HTML",
    )
    await callback.message.answer(
        tr(provider.user, "model_active", model=model.model_name) if provider.user
        else f"Now active: <b>{model.model_name}</b>.",
        reply_markup=chat_menu(user_lang),
    )


@router.callback_query(F.data == "chat_back_from_models")
async def chat_back_from_models(callback: CallbackQuery, session: AsyncSession):
    from keyboards.menus import chat_menu
    await callback.answer()
    result = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
    user = result.scalar_one_or_none()
    lang = user.language if user else "ru"
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(
        tr(user, "chat_main_menu") if user else "Chat Main Menu:",
        reply_markup=chat_menu(lang),
    )


@router.message(StateFilter(ChatMode.active), F.text & ~F.text.startswith("/") & (F.text != "Сравнить") & (F.text != "Сменить модель") & (F.text != "Switch model") & (F.text != "Compare"))
async def handle_chat_mode_message(message: Message, session: AsyncSession, state: FSMContext):
    user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
    provider = await get_active_provider(session, user.id)
    if not provider:
        await message.answer(tr(user, "no_active_provider"))
        return

    # Quota check for system provider
    if provider.is_system:
        from services.system_provider import check_quota, increment_quota
        allowed, msg = await check_quota(session, user.id, provider.id, lang=user.language or "ru")
        if not allowed:
            await message.answer(msg)
            return

    await message.bot.send_chat_action(message.chat.id, "typing")
    
    # Получаем активную сессию для истории
    chat_session = await get_or_create_active_session(session, user.id, provider.id)
    history = await get_history(session, user.id, provider.id, provider.active_model.context_length if provider.active_model else 20, chat_type="dm")
    
    from services.ai_client import send_message_stream
    stream_gen = send_message_stream(provider, history, message.text, lang=user.language or "ru")
    from keyboards.menus import chat_menu
    reply, last_msg = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user), save_reasoning=is_savereasoning_enabled(user), lang=user.language or "ru")
    if not reply.startswith("[!]"):
        await save_messages(session, user.id, provider.id, message.text, reply, chat_type="dm", session_id=chat_session.id)
        # Увеличиваем счётчик квоты для системного провайдера
        if provider.is_system:
            await increment_quota(session, user.id, provider.id)
    
    # Авто-именование сессии
    if chat_session.name == tr(None, "session_name_default"):
        msgs = await get_session_messages(session, chat_session.id)
        user_msgs = [m for m in msgs if m.role == "user"]
        if len(user_msgs) >= 2:
            await auto_name_session(session, chat_session.id, msgs)
    
    try:
        await message.answer(reply_markup=chat_menu(user.language))
    except:
        pass

@router.message(StateFilter(None), F.text & ~F.text.startswith("/"))
async def handle_chat_message(message: Message, session: AsyncSession, state: FSMContext, bot_username: str | None = None):
    # Игнорируем кнопки меню
    MENU_TEXTS = {"Чат", "Chat", "Провайдеры", "Providers", "Настройки", "Settings", "Назад", "Back", "Отмена", "Cancel", "Сравнить", "Compare", "Очистить историю", "Clear history", "Новый чат", "New chat", "Главная", "Home", "Помощь", "Help", "Вайбкодинг", "Vibe Coding", "Сменить провайдера", "Switch provider"}
    if message.text in MENU_TEXTS:
        return

    # Определяем тип чата
    chat_type = message.chat.type

    # В ЛС вне чата — подсказка
    if chat_type == "private":
        lang = message.from_user.language_code or "ru" if message.from_user else "ru"
        await message.answer(tr(lang, "press_chat"))
        return

    if chat_type in ("group", "supergroup"):
        # В группе проверяем условия ответа
        should_respond, provider_tg_id = await should_respond_in_group(message, session, bot_username)
        if not should_respond:
            return

        if provider_tg_id is not None and provider_tg_id != message.from_user.id:
            # Используем чужой API (public mode)
            api_owner = await get_or_create_user(session, provider_tg_id, None)
        else:
            # Используем API отправителя
            api_owner = await get_or_create_user(session, message.from_user.id, message.from_user.username)

        user = api_owner
        provider = await get_active_provider(session, user.id)
    else:
        user = await get_or_create_user(session, message.from_user.id, message.from_user.username)
        provider = await get_active_provider(session, user.id)
        api_owner = user

    if not provider:
        lang = user.language or "ru"
        if chat_type in ("group", "supergroup"):
            await message.reply(tr(lang, "group_no_provider"))
        else:
            await message.answer(tr(lang, "no_provider_private"))
        return

    # Quota check for system provider
    if provider.is_system:
        from services.system_provider import check_quota, increment_quota
        allowed, msg = await check_quota(session, user.id, provider.id, lang=user.language or "ru")
        if not allowed:
            await message.answer(msg)
            return

    # Circuit breaker — проверяем, не заблокирован ли провайдер
    from services.circuit_breaker import get_circuit_breaker
    cb = get_circuit_breaker()
    blocked_msg = cb.blocked_message(provider.id, lang=user.language or "ru")
    if blocked_msg:
        await message.answer(blocked_msg)
        return

    # Показываем «печатает...»
    await message.bot.send_chat_action(message.chat.id, "typing")

    # Получаем активную сессию
    chat_session = await get_or_create_active_session(session, api_owner.id, provider.id)

    # В группах — история по API-владельцу
    if chat_type in ("group", "supergroup"):
        history = await get_history(session, api_owner.id, provider.id, provider.active_model.context_length if provider.active_model else 20,
                                     chat_type="group", chat_id=message.chat.id)
    else:
        history = await get_history(session, user.id, provider.id, provider.active_model.context_length if provider.active_model else 20)

    # Стриминг + отправка (без дублирования)
    from services.ai_client import send_message_stream
    stream_gen = send_message_stream(provider, history, message.text, lang=user.language or "ru")
    reply, last_msg = await stream_and_send(message, stream_gen, show_reasoning=is_reasoning_enabled(user), save_reasoning=is_savereasoning_enabled(user), lang=user.language or "ru")

    # Circuit breaker — записываем результат
    if reply.startswith("[!]"):
        cb.record_failure(provider.id)
    else:
        cb.record_success(provider.id)

    # Сохраняем сообщения (только если не ошибка)
    if not reply.startswith("[!]"):
        await save_messages(session, api_owner.id, provider.id, message.text, reply,
                            chat_type=chat_type if chat_type in ("group", "supergroup") else "dm",
                            chat_id=message.chat.id if chat_type in ("group", "supergroup") else None,
                            session_id=chat_session.id)
        # Увеличиваем счётчик квоты для системного провайдера
        if provider.is_system:
            from services.system_provider import increment_quota
            await increment_quota(session, user.id, provider.id)

    # В группах сохраняем BotResponse для reply-маршрутизации
    if chat_type in ("group", "supergroup") and last_msg:
        br = BotResponse(
            chat_id=message.chat.id,
            message_id=last_msg.message_id,
            user_id=api_owner.id,
        )
        session.add(br)
        await session.commit()
