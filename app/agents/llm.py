"""One client for Gemini and Groq: both accept OpenAI-style chat requests."""
import json
import time

import httpx
from pydantic import BaseModel, ValidationError

from app.config import settings
from app.workflows.retry import with_retry

PROVIDERS = {
    "gemini": {
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "model": "gemini-3.5-flash-lite",
        "extra": {},
    },
    "groq": {
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "model": "openai/gpt-oss-20b",
        "extra": {"reasoning_effort": "low", "temperature": 0},
    },
}


class LLMUnavailable(Exception):
    """Network error, timeout, rate limit or bad configuration."""


class LLMInvalidOutput(Exception):
    """The model never produced output matching the schema."""

    def __init__(self, calls: list[dict]):
        super().__init__("invalid LLM output")
        self.calls = calls


def redact(data: dict) -> dict:
    """Keep addresses out of the event log."""
    return {
        key: redact(value) if isinstance(value, dict)
        else "[redacted]" if key == "new_address" and value
        else value
        for key, value in data.items()
    }


class LLMClient:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        self.transport = transport  # tests inject a fake one

    def complete[T: BaseModel](
        self, system: str, user: str, schema: type[T]
    ) -> tuple[T, list[dict]]:
        system += "\nReply with one JSON object matching this JSON Schema:\n"
        system += json.dumps(schema.model_json_schema())
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        calls = []
        for _attempt in range(2):  # first try + one correction
            content, meta = self._call(messages)
            calls.append(meta)
            try:
                result = schema.model_validate_json(content)
            except ValidationError as exc:
                meta["error"] = "invalid_output"
                messages += [
                    {"role": "assistant", "content": content},
                    {"role": "user", "content": f"Invalid: {str(exc)[:800]}\nSend corrected JSON only."},
                ]
                continue
            meta["structured_output"] = redact(result.model_dump(mode="json"))
            return result, calls
        raise LLMInvalidOutput(calls)

    def _call(self, messages: list[dict]) -> tuple[str, dict]:
        provider = PROVIDERS[settings.llm_provider]
        key = getattr(settings, f"{settings.llm_provider}_api_key")
        if not key:
            raise LLMUnavailable(f"{settings.llm_provider.upper()}_API_KEY is not set")
        model = settings.llm_model or provider["model"]
        body = {
            "model": model,
            "messages": messages,
            "response_format": {"type": "json_object"},
            **provider["extra"],
        }

        started = time.perf_counter()
        try:
            with httpx.Client(transport=self.transport, timeout=30) as client:
                response = client.post(
                    provider["url"], json=body, headers={"Authorization": f"Bearer {key}"}
                )
            response.raise_for_status()
            data = response.json()
            content = data["choices"][0]["message"]["content"] or ""
        except httpx.HTTPStatusError as exc:
            raise LLMUnavailable(f"HTTP {exc.response.status_code} from {model}") from exc
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
            raise LLMUnavailable(f"{type(exc).__name__} from {model}") from exc

        usage = data.get("usage") or {}
        tokens_in = usage.get("prompt_tokens")
        tokens_out = usage.get("completion_tokens")
        cost = None
        prices = (settings.llm_input_price, settings.llm_output_price)
        if None not in (*prices, tokens_in, tokens_out):
            cost = (tokens_in * prices[0] + tokens_out * prices[1]) / 1_000_000
        return content, {
            "model": model,
            "request_id": data.get("id"),
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "estimated_cost_usd": cost,
        }


def is_transient(exc: Exception) -> bool:
    cause = exc.__cause__
    if isinstance(cause, httpx.HTTPStatusError):
        return cause.response.status_code in (429, 500, 502, 503, 504)
    return isinstance(cause, httpx.TransportError)  # includes timeouts


class RetryingLLMClient(LLMClient):
    """Retries rate limits, server errors and network problems."""

    def _call(self, messages: list[dict]) -> tuple[str, dict]:
        call = super()._call
        return with_retry(lambda: call(messages), is_transient)


def get_llm() -> LLMClient:
    return RetryingLLMClient()