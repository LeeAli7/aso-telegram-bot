import re
import urllib.parse
from typing import Optional, Union
from aiogram.types import Message
import httpx


class ValidationError(Exception):
    """Ошибка валидации"""
    pass


class InputValidator:
    """Валидатор пользовательского ввода"""
    
    @staticmethod
    def validate_api_key(key: str, provider_type: str = "openai") -> bool:
        """Валидация API ключа"""
        if not key or len(key.strip()) < 10:
            return False
        
        key = key.strip()
        
        # Basic validation for different providers
        if provider_type.lower() == "openai":
            # OpenAI API keys usually start with sk-
            return key.startswith("sk-") and len(key) >= 20
        elif provider_type.lower() == "groq":
            # Groq API keys usually start with gsk_
            return key.startswith("gsk_") and len(key) >= 20
        elif provider_type.lower() == "ollama":
            # Ollama doesn't require API key validation
            return True
        
        # Generic validation - non-empty and reasonable length
        return len(key) >= 10
    
    @staticmethod
    def validate_url(url: str) -> bool:
        """Валидация URL"""
        try:
            result = urllib.parse.urlparse(url)
            return all([result.scheme, result.netloc])
        except:
            return False
    
    @staticmethod
    def validate_model_name(model: str) -> bool:
        """Валидация названия модели"""
        if not model or len(model.strip()) < 1:
            return False
        
        model = model.strip()
        # Basic model name validation (alphanumeric, hyphens, underscores, dots)
        return bool(re.match(r'^[a-zA-Z0-9_.-]+$', model))
    
    @staticmethod
    def validate_temperature(temp: Union[str, float]) -> float:
        """Валидация температуры"""
        try:
            temp_value = float(temp) if isinstance(temp, str) else temp
            if 0.0 <= temp_value <= 2.0:
                return temp_value
            raise ValidationError("Temperature must be between 0.0 and 2.0")
        except (ValueError, TypeError):
            raise ValidationError("Invalid temperature value")
    
    @staticmethod
    def validate_context_length(length: Union[str, int]) -> int:
        """Валидация длины контекста"""
        try:
            length_value = int(length) if isinstance(length, str) else length
            if 1 <= length_value <= 200:
                return length_value
            raise ValidationError("Context length must be between 1 and 200")
        except (ValueError, TypeError):
            raise ValidationError("Invalid context length")
    
    @staticmethod
    async def validate_provider_url(message: Message, url: str, provider_type: str) -> bool:
        """Проверка доступности URL провайдера"""
        if not InputValidator.validate_url(url):
            await message.answer("❌ Invalid URL format. Please enter a valid URL.")
            return False
        
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(url, follow_redirects=True)
                # For most providers, we just want to ensure the URL is reachable
                if response.status_code < 500:
                    return True
                await message.answer("❌ Provider URL is not accessible. Please check the URL.")
                return False
        except httpx.TimeoutException:
            await message.answer("❌ Connection timeout. Please check your network and try again.")
            return False
        except Exception as e:
            await message.answer(f"❌ Error checking URL: {e}")
            return False
    
    @staticmethod
    def validate_telegram_user_id(user_id: Union[str, int]) -> int:
        """Валидация Telegram ID"""
        try:
            return int(user_id)
        except (ValueError, TypeError):
            raise ValidationError("Invalid Telegram user ID")


class MessageValidator:
    """Валидатор сообщений"""
    
    @staticmethod
    def is_mention_in_text(text: str, target_names: list[str]) -> bool:
        """Проверка, содержит ли текст упоминания целевых имен"""
        if not text or not target_names:
            return False
        
        text_lower = text.lower()
        return any(name.lower() in text_lower for name in target_names)
    
    @staticmethod
    def extract_mentioned_name(text: str, target_names: list[str]) -> Optional[str]:
        """Извлечение упомянутого имени из текста"""
        if not text or not target_names:
            return None
        
        text_lower = text.lower()
        for name in target_names:
            if name.lower() in text_lower:
                return name
        return None