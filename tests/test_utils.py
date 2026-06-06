import pytest
from unittest.mock import AsyncMock, MagicMock
from utils.validators import InputValidator, MessageValidator
from utils.name_detector import GroupMentionDetector


class TestInputValidator:
    """Тесты для InputValidator"""
    
    def test_validate_api_key_openai(self):
        """Тест валидации OpenAI API ключа"""
        # Валидные ключи
        assert InputValidator.validate_api_key("sk-test1234567890abcdef") == True
        assert InputValidator.validate_api_key("sk-1234567890abcdef1234567890") == True
        
        # Невалидные ключи
        assert InputValidator.validate_api_key("invalid_key") == False
        assert InputValidator.validate_api_key("") == False
        assert InputValidator.validate_api_key("sk-") == False
    
    def test_validate_url(self):
        """Тест валидации URL"""
        # Валидные URL
        assert InputValidator.validate_url("https://api.openai.com/v1") == True
        assert InputValidator.validate_url("http://localhost:8000") == True
        assert InputValidator.validate_url("https://example.com/path") == True
        
        # Невалидные URL
        assert InputValidator.validate_url("invalid-url") == False
        assert InputValidator.validate_url("") == False
        assert InputValidator.validate_url("https://") == False
    
    def test_validate_temperature(self):
        """Тест валидации температуры"""
        # Валидные значения
        assert InputValidator.validate_temperature(0.5) == 0.5
        assert InputValidator.validate_temperature("0.7") == 0.7
        assert InputValidator.validate_temperature("1.0") == 1.0
        
        # Невалидные значения
        with pytest.raises(Exception):
            InputValidator.validate_temperature(-1.0)
        with pytest.raises(Exception):
            InputValidator.validate_temperature(3.0)
        with pytest.raises(Exception):
            InputValidator.validate_temperature("invalid")
    
    def test_validate_context_length(self):
        """Тест валидации длины контекста"""
        # Валидные значения
        assert InputValidator.validate_context_length(10) == 10
        assert InputValidator.validate_context_length("20") == 20
        assert InputValidator.validate_context_length(200) == 200
        
        # Невалидные значения
        with pytest.raises(Exception):
            InputValidator.validate_context_length(0)
        with pytest.raises(Exception):
            InputValidator.validate_context_length(300)
        with pytest.raises(Exception):
            InputValidator.validate_context_length("invalid")


class TestMessageValidator:
    """Тесты для MessageValidator"""
    
    def test_is_mention_in_text(self):
        """Тест проверки упоминаний в тексте"""
        target_names = ["jack", "ken"]
        
        # С упоминаниями
        assert MessageValidator.is_mention_in_text("hey jack, how are you?", target_names) == True
        assert MessageValidator.is_mention_in_text("ken, can you help?", target_names) == True
        assert MessageValidator.is_mention_in_text("Jack and Ken are here", target_names) == True
        
        # Без упоминаний
        assert MessageValidator.is_mention_in_text("hello world", target_names) == False
        assert MessageValidator.is_mention_in_text("", target_names) == False
        assert MessageValidator.is_mention_in_text(None, target_names) == False


class TestGroupMentionDetector:
    """Тесты для GroupMentionDetector"""
    
    def setup_method(self):
        """Настройка перед каждым тестом"""
        self.detector = GroupMentionDetector()
    
    def test_has_mention(self):
        """Тест проверки наличия упоминаний"""
        # С упоминаниями (кириллические варианты из NAME_VARIATIONS)
        assert self.detector.has_mention("привет джек, как дела?") == True
        assert self.detector.has_mention("кен, помоги") == True
        assert self.detector.has_mention("кенчик пришёл") == True
        assert self.detector.has_mention("жека и джек здесь") == True

        # Без упоминаний
        assert self.detector.has_mention("hello world") == False
        assert self.detector.has_mention("") == False
        assert self.detector.has_mention(None) == False

    def test_get_mentioned_names(self):
        """Тест извлечения упомянутых имен"""
        # Одно упоминание
        assert self.detector.get_mentioned_names("привет джек") == ["jack"]

        # Множественные упоминания
        names = self.detector.get_mentioned_names("джек и кен здесь")
        assert "jack" in names
        assert "ken" in names

        # Без упоминаний
        assert self.detector.get_mentioned_names("hello world") == []

    def test_is_direct_mention(self):
        """Тест проверки прямого упоминания"""
        # Прямые упоминания (имя в начале сообщения)
        assert self.detector.is_direct_mention("джек, помоги") == True
        assert self.detector.is_direct_mention("Кенчик, привет!") == True
        assert self.detector.is_direct_mention("Жека, ты где?") == True

        # Непрямые упоминания (имя в середине)
        assert self.detector.is_direct_mention("привет джек как дела") == False
        assert self.detector.is_direct_mention("hello world") == False

    def test_should_respond(self):
        """Тест определения необходимости ответа"""
        # Мок сообщения для группового чата с упоминанием
        mock_group_message = MagicMock()
        mock_group_message.chat.type = "group"
        mock_group_message.text = "привет джек, как дела?"
        mock_group_message.caption = None
        mock_group_message.reply_to_message = None

        # Мок сообщения для личного чата
        mock_dm_message = MagicMock()
        mock_dm_message.chat.type = "private"
        mock_dm_message.text = "hello"

        # Групповые чаты с упоминаниями должны отвечать
        assert self.detector.should_respond(mock_group_message) == True

        # Личные чаты не должны обрабатываться этим методом
        assert self.detector.should_respond(mock_dm_message) == False