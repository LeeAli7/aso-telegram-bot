import json
import asyncio
import logging
import httpx
from database.models import Provider, Message, Model
from dataclasses import dataclass
from typing import Optional, AsyncIterator
from services.ai_logger import log_ai_request
from services.translations import tr

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
RETRY_BACKOFF = (1, 2, 4)  # секунды


def _should_retry(status_code: int) -> bool:
    return status_code == 429 or status_code >= 500


async def _retry_request(method: str, url: str, **kwargs) -> httpx.Response:
    """Выполняет HTTP-запрос с retry для таймаутов, 429 и 5xx."""
    last_exc = None
    timeout = kwargs.pop("timeout", 180.0)
    for attempt in range(MAX_RETRIES):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.request(method, url, **kwargs)
            if _should_retry(response.status_code) and attempt < MAX_RETRIES - 1:
                delay = RETRY_BACKOFF[attempt]
                logger.warning(
                    "Request attempt %d/%d to %s returned %d, retrying in %ds",
                    attempt + 1, MAX_RETRIES, url, response.status_code, delay,
                )
                await asyncio.sleep(delay)
                continue
            return response
        except (httpx.TimeoutException, httpx.ConnectError) as e:
            last_exc = e
            if attempt < MAX_RETRIES - 1:
                delay = RETRY_BACKOFF[attempt]
                logger.warning(
                    "Request attempt %d/%d to %s failed (%s), retrying in %ds",
                    attempt + 1, MAX_RETRIES, url, type(e).__name__, delay,
                )
                await asyncio.sleep(delay)
            else:
                raise
    # Shouldn't reach here but just in case
    if last_exc:
        raise last_exc


@dataclass
class AIProvider:
    """Класс для работы с AI провайдером"""
    base_url: str
    api_key: str
    model: str
    system_prompt: str = "You are a helpful AI assistant."
    temperature: float = 0.7
    context_length: int = 20
    lang: str = "ru"

    def _build_messages(self, user_text: str, history: list = None) -> list[dict]:
        """Собирает messages для запроса."""
        messages = []
        if self.system_prompt:
            messages.append({"role": "system", "content": self.system_prompt})
        if history:
            for msg in history:
                if isinstance(msg, dict):
                    if msg.get("role") in ("user", "assistant"):
                        messages.append({"role": msg["role"], "content": msg["content"]})
                elif msg.role in ("user", "assistant"):
                    messages.append({"role": msg.role, "content": msg.content})
        messages.append({"role": "user", "content": user_text})
        return messages

    async def generate_response(self, user_text: str, history: list = None) -> str:
        """Генерирует ответ от AI провайдера (без стриминга) с retry."""
        messages = self._build_messages(user_text, history)
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "stream": False,
        }
        url = f"{self.base_url.rstrip('/')}/chat/completions"

        try:
            response = await _retry_request("POST", url, json=payload, headers=headers)

            if response.status_code == 200:
                data = response.json()
                return data["choices"][0]["message"].get("content") or ""

            try:
                error_data = response.json()
                error_msg = error_data.get("error", {}).get("message", response.text)
            except Exception:
                error_msg = response.text

            return tr(self.lang, "ai_error_status", status_code=response.status_code, error_msg=error_msg)

        except httpx.TimeoutException:
            logger.error("Timeout connecting to %s", self.base_url)
            return tr(self.lang, "ai_error_timeout")
        except httpx.ConnectError:
            logger.error("Connection failed to %s", self.base_url)
            return tr(self.lang, "ai_error_connection", base_url=self.base_url)
        except Exception as e:
            logger.exception("Unexpected error calling %s", self.base_url)
            return tr(self.lang, "ai_error_unexpected", error=str(e))

    async def generate_response_stream(
        self, user_text: str, history: list = None
    ) -> AsyncIterator[tuple[str, str]]:
        """
        Стриминг-версия: генерирует ответ по частям с retry на этапе подключения.
        Возвращает кортежи (content_chunk, reasoning_chunk).
        Таймаут на каждый чанк — 30 секунд (если провайдер заткнулся, не виснем).
        """
        messages = self._build_messages(user_text, history)
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "stream": True,
        }
        url = f"{self.base_url.rstrip('/')}/chat/completions"

        CHUNK_TIMEOUT = 30.0  # секунд без единого байта от провайдера

        # Retry connection setup only (not mid-stream)
        last_error = None
        for attempt in range(MAX_RETRIES):
            try:
                async with httpx.AsyncClient(timeout=180.0) as client:
                    async with client.stream("POST", url, json=payload, headers=headers) as response:
                        if response.status_code != 200:
                            error_text = ""
                            async for chunk in response.aiter_text():
                                error_text += chunk
                            try:
                                error_data = json.loads(error_text)
                                error_msg = error_data.get("error", {}).get("message", error_text)
                            except Exception:
                                error_msg = error_text[:300]
                            if _should_retry(response.status_code) and attempt < MAX_RETRIES - 1:
                                delay = RETRY_BACKOFF[attempt]
                                logger.warning(
                                    "Stream request attempt %d/%d returned %d, retrying in %ds",
                                    attempt + 1, MAX_RETRIES, response.status_code, delay,
                                )
                                await asyncio.sleep(delay)
                                continue  # retry outer loop
                            yield (tr(self.lang, "ai_error_status", status_code=response.status_code, error_msg=error_msg), "")
                            return

                        # Streaming success — yield chunks with per-line timeout
                        lines_iter = response.aiter_lines().__aiter__()
                        while True:
                            try:
                                line = await asyncio.wait_for(
                                    lines_iter.__anext__(),
                                    timeout=CHUNK_TIMEOUT,
                                )
                            except asyncio.TimeoutError:
                                logger.warning(
                                    "Stream timed out (no data for %.0fs) from %s — yielding partial result",
                                    CHUNK_TIMEOUT, self.base_url,
                                )
                                return  # exit cleanly with what we have
                            except StopAsyncIteration:
                                return  # stream ended normally

                            if not line or not line.startswith("data: "):
                                continue
                            data_str = line[6:]
                            if data_str == "[DONE]":
                                return

                            try:
                                chunk_data = json.loads(data_str)
                                delta = chunk_data["choices"][0].get("delta", {})
                                content = delta.get("content") or ""
                                reasoning = delta.get("reasoning_content") or ""
                                if content or reasoning:
                                    yield (content, reasoning)
                            except (json.JSONDecodeError, KeyError, IndexError):
                                continue

            except (httpx.TimeoutException, httpx.ConnectError) as e:
                last_error = e
                if attempt < MAX_RETRIES - 1:
                    delay = RETRY_BACKOFF[attempt]
                    logger.warning(
                        "Stream connect attempt %d/%d failed, retrying in %ds",
                        attempt + 1, MAX_RETRIES, delay,
                    )
                    await asyncio.sleep(delay)
                else:
                    logger.error("Stream connection failed after %d attempts", MAX_RETRIES)

        if last_error:
            if isinstance(last_error, httpx.TimeoutException):
                yield (tr(self.lang, "ai_error_timeout"), "")
            elif isinstance(last_error, httpx.ConnectError):
                yield (tr(self.lang, "ai_error_connection", base_url=self.base_url), "")
            else:
                yield (tr(self.lang, "ai_error_connection_detail", error=str(last_error)), "")


async def send_message(
    provider: Provider,
    history: list[Message],
    user_text: str,
    user_id: int = 0,
    model: Model | None = None,
    lang: str = "ru",
) -> str:
    """Отправляет запрос к провайдеру (без стриминга)."""
    import time
    start = time.monotonic()
    m = model or provider.active_model
    ai_provider = AIProvider(
        base_url=provider.base_url,
        api_key=provider.get_api_key(),
        model=m.model_name if m else (provider.active_model.model_name if provider.active_model else "unknown"),
        system_prompt="Your name is Aso. You are a helpful AI assistant created by Ali.\n\n"
        "📌 FORMATTING RULES:\n"
        "- For chemical formulas and math: use PLAIN TEXT with Unicode subscripts/superscripts (e.g. H₂SO₄, T₁/₂ = 10 years, ^14C, k₂/k₁)\n"
        "- For simple formulas: write inline like 'A_total(t)' or 'k_2/k_1'\n"
        "- NEVER use LaTeX $$ or $ delimiters — they are NOT supported\n"
        "- NEVER use Markdown tables (| symbols) for formulas, fractions, or math expressions\n"
        "- For data tables: use valid Markdown tables WITH separator line (|---|---|)\n"
        "- Bold: **text**, Italic: *text*, Code: `code`\n"
        "- DO NOT wrap individual symbols in | characters\n",
        temperature=m.temperature if m else (provider.active_model.temperature if provider.active_model else 0.7),
        context_length=m.context_length if m else (provider.active_model.context_length if provider.active_model else 20),
        lang=lang,
    )

    result = await ai_provider.generate_response(user_text, history)
    if user_id and provider.id:
        latency = time.monotonic() - start
        asyncio.ensure_future(log_ai_request(
            user_id=user_id,
            provider_id=provider.id,
            model=m.model_name if m else (provider.active_model.model_name if provider.active_model else "unknown"),
            latency=latency,
            status="error" if result.startswith("⚠️") else "success",
            error_message=result if result.startswith("⚠️") else "",
        ))
    return result


async def send_message_stream(
    provider: Provider,
    history: list,
    user_text: str,
    user_id: int = 0,
    model: Model | None = None,
    lang: str = "ru",
) -> AsyncIterator[tuple[str, str]]:
    """Отправляет запрос к провайдеру со стримингом."""

    import time
    start = time.monotonic()
    m = model or provider.active_model
    ai_provider = AIProvider(
        base_url=provider.base_url,
        api_key=provider.get_api_key(),
        model=m.model_name if m else (provider.active_model.model_name if provider.active_model else "unknown"),
        system_prompt="Your name is Aso. You are a helpful AI assistant created by Ali.\n\n"
        "📌 FORMATTING RULES:\n"
        "- For chemical formulas and math: use PLAIN TEXT with Unicode subscripts/superscripts (e.g. H₂SO₄, T₁/₂ = 10 years, ^14C, k₂/k₁)\n"
        "- For simple formulas: write inline like 'A_total(t)' or 'k_2/k_1'\n"
        "- NEVER use LaTeX $$ or $ delimiters — they are NOT supported\n"
        "- NEVER use Markdown tables (| symbols) for formulas, fractions, or math expressions\n"
        "- For data tables: use valid Markdown tables WITH separator line (|---|---|)\n"
        "- Bold: **text**, Italic: *text*, Code: `code`\n"
        "- DO NOT wrap individual symbols in | characters\n",
        temperature=m.temperature if m else (provider.active_model.temperature if provider.active_model else 0.7),
        context_length=m.context_length if m else (provider.active_model.context_length if provider.active_model else 20),
        lang=lang,
    )

    collected = []
    status = "success"
    error_message = ""
    async for chunk in ai_provider.generate_response_stream(user_text, history):
        content = chunk[0] if chunk else ""
        if content.startswith("⚠️"):
            status = "error"
            error_message = content
        collected.append(content)
        yield chunk

    if user_id and provider.id:
        latency = time.monotonic() - start
        total_len = sum(len(c) for c in collected)
        asyncio.ensure_future(log_ai_request(
            user_id=user_id,
            provider_id=provider.id,
            model=m.model_name if m else (provider.active_model.model_name if provider.active_model else "unknown"),
            tokens_output=max(1, total_len // 4),
            latency=latency,
            status=status,
            error_message=error_message,
        ))
