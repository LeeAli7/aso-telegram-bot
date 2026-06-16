"""OpenAI-совместимый провайдер."""
import json
import asyncio
import time
import httpx
import logging
from typing import AsyncIterator

from services.providers.base import BaseAIProvider, ProviderConfig, ProviderResponse
from services.circuit_breaker import get_circuit_breaker
from services.ai_logger import log_ai_request
from services.translations import tr

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
RETRY_BACKOFF = (1, 2, 4)


def _should_retry(status_code: int) -> bool:
    return status_code == 429 or status_code >= 500


class OpenAICompatibleProvider(BaseAIProvider):
    name = "openai_compat"

    async def _request(self, payload: dict, stream: bool = False) -> httpx.Response:
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        url = f"{self.config.base_url.rstrip('/')}/chat/completions"
        last_exc = None

        for attempt in range(MAX_RETRIES):
            try:
                async with httpx.AsyncClient(timeout=180.0) as client:
                    if stream:
                        resp = await client.post(url, json=payload, headers=headers)
                    else:
                        resp = await client.post(url, json=payload, headers=headers)
                if _should_retry(resp.status_code) and attempt < MAX_RETRIES - 1:
                    delay = RETRY_BACKOFF[attempt]
                    logger.warning("Retry %d/%d for %s: status %d", attempt + 1, MAX_RETRIES, url, resp.status_code)
                    await asyncio.sleep(delay)
                    continue
                return resp
            except (httpx.TimeoutException, httpx.ConnectError) as e:
                last_exc = e
                if attempt < MAX_RETRIES - 1:
                    await asyncio.sleep(RETRY_BACKOFF[attempt])
                else:
                    raise
        raise last_exc or RuntimeError("Max retries exceeded")

    async def generate(self, messages: list[dict], user_id: int = 0, lang: str = "ru") -> ProviderResponse:
        start = time.monotonic()
        provider_id = getattr(self, "_provider_id", 0)
        cb = get_circuit_breaker()

        blocked_msg = cb.blocked_message(provider_id, lang=lang)
        if blocked_msg:
            return ProviderResponse(content=blocked_msg, status="error", latency=0)

        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "stream": False,
        }
        try:
            resp = await self._request(payload, stream=False)
            latency = time.monotonic() - start
            if resp.status_code == 200:
                data = resp.json()
                choice = data["choices"][0]["message"]
                usage = data.get("usage", {})
                cb.record_success(provider_id)
                response = ProviderResponse(
                    content=choice.get("content") or "",
                    reasoning=choice.get("reasoning_content") or "",
                    model=self.config.model,
                    provider_name=self.name,
                    latency=latency,
                    tokens_input=usage.get("prompt_tokens", 0),
                    tokens_output=usage.get("completion_tokens", 0),
                    status="success",
                )
            else:
                cb.record_failure(provider_id)
                error_msg = self._extract_error(resp)
                response = ProviderResponse(
                    content=tr(lang, "ai_error_status", status_code=resp.status_code, error_msg=error_msg),
                    status="error",
                    latency=latency,
                )
        except httpx.TimeoutException:
            cb.record_failure(provider_id)
            response = ProviderResponse(content=tr(lang, "ai_error_timeout"), status="error")
        except httpx.ConnectError:
            cb.record_failure(provider_id)
            response = ProviderResponse(
                content=tr(lang, "ai_error_connection", base_url=self.config.base_url),
                status="error",
            )
        except Exception as e:
            cb.record_failure(provider_id)
            logger.exception("Unexpected error")
            response = ProviderResponse(content=tr(lang, "ai_error_unexpected", error=e), status="error")

        if user_id and provider_id:
            asyncio.ensure_future(log_ai_request(
                user_id=user_id,
                provider_id=provider_id,
                model=self.config.model,
                tokens_input=response.tokens_input,
                tokens_output=response.tokens_output,
                latency=response.latency,
                status=response.status,
                error_message="" if response.status == "success" else response.content,
            ))
        return response

    async def stream(self, messages: list[dict], user_id: int = 0, lang: str = "ru") -> AsyncIterator[tuple[str, str]]:
        provider_id = getattr(self, "_provider_id", 0)
        cb = get_circuit_breaker()

        blocked_msg = cb.blocked_message(provider_id, lang=lang)
        if blocked_msg:
            yield (blocked_msg, "")
            return

        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "stream": True,
        }
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        url = f"{self.config.base_url.rstrip('/')}/chat/completions"
        start = time.monotonic()
        collected = []
        status = "success"
        error_message = ""

        for attempt in range(MAX_RETRIES):
            try:
                async with httpx.AsyncClient(timeout=180.0) as client:
                    async with client.stream("POST", url, json=payload, headers=headers) as resp:
                        if resp.status_code != 200:
                            error_text = ""
                            async for chunk in resp.aiter_text():
                                error_text += chunk
                            if _should_retry(resp.status_code) and attempt < MAX_RETRIES - 1:
                                await asyncio.sleep(RETRY_BACKOFF[attempt])
                                continue
                            error_msg = self._extract_error_text(error_text)
                            cb.record_failure(provider_id)
                            status = "error"
                            error_message = error_msg
                            yield (tr(lang, "ai_error_status", status_code=resp.status_code, error_msg=error_msg), "")
                            return

                        cb.record_success(provider_id)
                        async for line in resp.aiter_lines():
                            if not line or not line.startswith("data: "):
                                continue
                            data_str = line[6:]
                            if data_str == "[DONE]":
                                self._log_stream_result(user_id, provider_id, start, collected, status, error_message)
                                return
                            try:
                                chunk_data = json.loads(data_str)
                                delta = chunk_data["choices"][0].get("delta", {})
                                content = delta.get("content") or ""
                                reasoning = delta.get("reasoning_content") or ""
                                if content or reasoning:
                                    collected.append(content + reasoning)
                                    yield (content, reasoning)
                            except (json.JSONDecodeError, KeyError, IndexError):
                                continue
                        self._log_stream_result(user_id, provider_id, start, collected, status, error_message)
                        return
            except (httpx.TimeoutException, httpx.ConnectError) as e:
                cb.record_failure(provider_id)
                if attempt < MAX_RETRIES - 1:
                    await asyncio.sleep(RETRY_BACKOFF[attempt])
                else:
                    status = "error"
                    if isinstance(e, httpx.TimeoutException):
                        error_message = "timeout"
                        yield (tr(lang, "ai_error_timeout"), "")
                    else:
                        error_message = "connect_error"
                        yield (tr(lang, "ai_error_connection", base_url=self.config.base_url), "")
                    self._log_stream_result(user_id, provider_id, start, collected, status, error_message)

    def _log_stream_result(self, user_id: int, provider_id: int, start: float, collected: list[str], status: str, error_message: str):
        if user_id and provider_id:
            latency = time.monotonic() - start
            total_chars = sum(len(c) for c in collected)
            asyncio.ensure_future(log_ai_request(
                user_id=user_id,
                provider_id=provider_id,
                model=self.config.model,
                tokens_input=0,
                tokens_output=max(1, total_chars // 4),
                latency=latency,
                status=status,
                error_message=error_message,
            ))

    def _extract_error(self, resp: httpx.Response) -> str:
        try:
            data = resp.json()
            return data.get("error", {}).get("message", resp.text)
        except Exception:
            return resp.text[:300]

    def _extract_error_text(self, error_text: str) -> str:
        try:
            data = json.loads(error_text)
            return data.get("error", {}).get("message", error_text)
        except Exception:
            return error_text[:300]

    async def list_models(self) -> list[str]:
        url = f"{self.config.base_url.rstrip('/')}/models"
        headers = {"Authorization": f"Bearer {self.config.api_key}"}
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                return [m["id"] for m in data.get("data", [])]
        except Exception:
            pass
        return [self.config.model]
