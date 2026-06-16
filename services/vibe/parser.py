"""Парсинг ответа AI — извлечение файловых блоков."""
import re
from pathlib import Path

from services.vibe.files import delete_file
from services.translations import tr

FILE_BLOCK_PATTERN = re.compile(
    r'```([^\n`]+)\n([\s\S]*?)```',
    re.MULTILINE
)

_LANGUAGE_NAMES = {
    'python', 'javascript', 'typescript', 'js', 'ts',
    'html', 'css', 'bash', 'sh', 'json', 'yaml', 'toml',
    'rust', 'go', 'java', 'c', 'cpp', 'plaintext', 'text',
    'markdown', 'md', 'sql', 'xml', 'php', 'ruby', 'rb',
}


def looks_like_path(lang_hint: str) -> bool:
    """Проверяет, является ли подсказка путём к файлу, а не языком."""
    hint = lang_hint.strip()
    return '/' in hint or '\\' in hint or (
        '.' in hint and
        not hint.lower() in _LANGUAGE_NAMES
    )


def parse_ai_response(response: str, project_path: str = "", lang: str = "ru") -> tuple[str, list[str]]:
    """
    Парсит ответ AI.
    Возвращает (текст_для_пользователя, список_созданных_файлов).
    Файлы с путями автоматически записываются в project_path.
    Блоки DELETE path удаляют файлы.
    """
    root = Path(project_path).resolve()
    created_files = []
    text_parts = []
    last_end = 0

    for match in FILE_BLOCK_PATTERN.finditer(response):
        start, end = match.span()
        lang_hint = match.group(1).strip()
        code = match.group(2)

        if start > last_end:
            text_parts.append(response[last_end:start].strip())

        if lang_hint.upper().startswith("DELETE"):
            parts = lang_hint.split(None, 1)
            if len(parts) >= 2:
                file_to_delete = parts[1].strip()
                if delete_file(str(root), file_to_delete):
                    created_files.append(f"[удалён] {file_to_delete}")
                    text_parts.append(f"🗑 <code>{file_to_delete}</code> — удалён")
                else:
                    text_parts.append(tr(lang, "vibe_delete_file_not_found", file=file_to_delete))
            else:
                text_parts.append(f"```{lang_hint}\n{code}```")
            last_end = end
            continue

        if looks_like_path(lang_hint):
            file_path = (root / lang_hint.lstrip('/')).resolve()
            if not str(file_path).startswith(str(root)):
                text_parts.append(tr(lang, "vibe_path_outside_project", path=lang_hint))
                last_end = end
                continue
            file_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                file_path.write_text(code, encoding='utf-8')
                created_files.append(lang_hint)
                text_parts.append(f"<code>{lang_hint}</code> — сохранён")
            except Exception as e:
                text_parts.append(tr(lang, "vibe_save_error", path=lang_hint, error=e))
        else:
            text_parts.append(f"```{lang_hint}\n{code}```")

        last_end = end

    if last_end < len(response):
        text_parts.append(response[last_end:].strip())

    final_text = "\n\n".join(p for p in text_parts if p)
    return final_text, created_files
