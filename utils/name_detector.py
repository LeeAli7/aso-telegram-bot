import re
from typing import Optional, List
from aiogram.types import Message


class GroupMentionDetector:
    """Детектор упоминаний бота по имени в групповых чатах."""

    NAME_VARIATIONS: dict[str, list[str]] = {
        'jack': ['джек', 'джека', 'джеку', 'джеком', 'жек', 'жека', 'жеку', 'жеком'],
        'ken': ['кен', 'кенчик', 'кенчика', 'кенчику', 'кенчиком', 'кенни'],
    }

    def __init__(self):
        self.name_patterns: list[tuple[str, re.Pattern]] = self._compile_name_patterns()

    def _compile_name_patterns(self) -> list[tuple[str, re.Pattern]]:
        patterns: list[tuple[str, re.Pattern]] = []
        for base_name, variations in self.NAME_VARIATIONS.items():
            for variation in variations:
                pattern = re.compile(
                    rf'(?<!\w){re.escape(variation)}(?!\w)',
                    re.IGNORECASE | re.UNICODE,
                )
                patterns.append((base_name, pattern))
        return patterns

    def has_mention(self, text: str) -> bool:
        if not text:
            return False
        for _, pattern in self.name_patterns:
            if pattern.search(text):
                return True
        return False

    def get_mentioned_names(self, text: str) -> List[str]:
        if not text:
            return []
        mentioned: list[str] = []
        for base_name, pattern in self.name_patterns:
            if pattern.search(text):
                mentioned.append(base_name)
        return list(set(mentioned))

    def extract_mention_context(self, text: str) -> Optional[str]:
        if not text:
            return None
        for base_name, pattern in self.name_patterns:
            match = pattern.search(text)
            if match:
                start_pos = match.start()
                context = text[:start_pos].strip()
                return context if context else f"@{base_name}"
        return None

    def is_direct_mention(self, text: str) -> bool:
        """Проверяет, начинается ли текст с имени (прямое обращение)."""
        if not text:
            return False
        text_clean = text.lower().strip().rstrip(',.!?;')
        for _, pattern in self.name_patterns:
            if pattern.match(text_clean):
                return True
        if text_clean.startswith('@'):
            remaining = text_clean[1:].strip()
            for _, pattern in self.name_patterns:
                if pattern.match(remaining):
                    return True
        return False

    def should_respond(self, message: Message) -> bool:
        """Определяет, должен ли бот ответить в этом групповом сообщении."""
        if message.chat.type not in ('group', 'supergroup'):
            return False
        text = message.text or message.caption
        if not text:
            return False
        if self.is_direct_mention(text):
            return True
        if self.has_mention(text):
            return True
        # Ответ на реплай боту
        if (
            message.reply_to_message
            and message.reply_to_message.from_user
            and message.reply_to_message.from_user.is_bot
        ):
            return True
        return False

    def should_respond_text(self, text: str) -> bool:
        """Проверяет, есть ли упоминание имени в тексте (для тестов / чата)."""
        if not text:
            return False
        return self.is_direct_mention(text) or self.has_mention(text)
