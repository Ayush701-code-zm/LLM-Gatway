"""OpenAI provider adapter."""

from __future__ import annotations

import time
from typing import Any

from openai import AsyncOpenAI

from smartroute.config import settings
from smartroute.config.logger import logger
from smartroute.lib.chat_messages import openai_message_dicts
from smartroute.lib.secrets import is_real_secret
from smartroute.providers.interface import LLMProvider
from smartroute.types.gateway import LLMRequest, LLMResponse, LLMStreamChunk, ProviderHealthResult

MODEL_COSTS: dict[str, dict[str, float]] = {
    "gpt-4o": {"input": 2.5, "output": 10.0},
    "gpt-4o-mini": {"input": 0.15, "output": 0.6},
    "gpt-4-turbo": {"input": 10.0, "output": 30.0},
    "text-embedding-3-small": {"input": 0.02, "output": 0.0},
    "text-embedding-3-large": {"input": 0.13, "output": 0.0},
}


class OpenAIProvider(LLMProvider):
    name = "OPENAI"

    def __init__(self, api_key: str | None = None) -> None:
        key = api_key if is_real_secret(api_key) else (
            settings.OPENAI_API_KEY if is_real_secret(settings.OPENAI_API_KEY) else None
        )
        self._client = AsyncOpenAI(api_key=key) if key else None

    @property
    def is_configured(self) -> bool:
        return self._client is not None

    def _assert_configured(self) -> AsyncOpenAI:
        if not self._client:
            raise RuntimeError("OpenAI API key not configured")
        return self._client

    def _create_kwargs(self, request: LLMRequest, *, stream: bool) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": request.model,
            "messages": openai_message_dicts(request.messages),
            "stream": stream,
        }
        if request.max_tokens is not None:
            kwargs["max_tokens"] = request.max_tokens
        if request.temperature is not None:
            kwargs["temperature"] = request.temperature
        if request.tools:
            kwargs["tools"] = request.tools
        if request.tool_choice is not None:
            kwargs["tool_choice"] = request.tool_choice
        if stream:
            kwargs["stream_options"] = {"include_usage": True}
        return kwargs

    @staticmethod
    def _tool_calls_from_message(message: Any) -> list[dict[str, Any]] | None:
        raw = getattr(message, "tool_calls", None) or None
        if not raw:
            return None
        out: list[dict[str, Any]] = []
        for tc in raw:
            out.append(
                {
                    "id": getattr(tc, "id", None),
                    "type": getattr(tc, "type", "function"),
                    "function": {
                        "name": getattr(getattr(tc, "function", None), "name", None),
                        "arguments": getattr(getattr(tc, "function", None), "arguments", None),
                    },
                }
            )
        return out

    async def generate(self, request: LLMRequest) -> LLMResponse:
        client = self._assert_configured()
        start = time.time()

        completion = await client.chat.completions.create(**self._create_kwargs(request, stream=False))

        choice = completion.choices[0]
        usage = completion.usage
        tool_calls = self._tool_calls_from_message(choice.message)
        return LLMResponse(
            content=choice.message.content or "",
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            finish_reason=choice.finish_reason or ("tool_calls" if tool_calls else "stop"),
            latency_ms=int((time.time() - start) * 1000),
            model=completion.model,
            provider=self.name,
            raw_response=completion,
            tool_calls=tool_calls,
        )

    async def stream(self, request: LLMRequest, on_chunk) -> LLMResponse:
        client = self._assert_configured()
        start = time.time()

        stream = await client.chat.completions.create(**self._create_kwargs(request, stream=True))

        full_content = ""
        input_tokens = 0
        output_tokens = 0
        finish_reason = "stop"
        tool_acc: dict[int, dict[str, Any]] = {}

        async for chunk in stream:
            if not chunk.choices:
                if chunk.usage:
                    input_tokens = chunk.usage.prompt_tokens
                    output_tokens = chunk.usage.completion_tokens
                continue
            choice = chunk.choices[0]
            delta = choice.delta
            if delta and delta.content:
                full_content += delta.content
                result = on_chunk(LLMStreamChunk(content=delta.content, done=False))
                if result is not None:
                    await result
            if delta and getattr(delta, "tool_calls", None):
                for tc in delta.tool_calls:
                    idx = getattr(tc, "index", 0) or 0
                    slot = tool_acc.setdefault(
                        idx,
                        {
                            "id": None,
                            "type": "function",
                            "function": {"name": "", "arguments": ""},
                        },
                    )
                    if getattr(tc, "id", None):
                        slot["id"] = tc.id
                    if getattr(tc, "type", None):
                        slot["type"] = tc.type
                    fn = getattr(tc, "function", None)
                    if fn is not None:
                        if getattr(fn, "name", None):
                            slot["function"]["name"] += fn.name
                        if getattr(fn, "arguments", None):
                            slot["function"]["arguments"] += fn.arguments
            if choice.finish_reason:
                finish_reason = choice.finish_reason
            if chunk.usage:
                input_tokens = chunk.usage.prompt_tokens
                output_tokens = chunk.usage.completion_tokens

        tool_calls = [tool_acc[i] for i in sorted(tool_acc.keys())] or None
        if tool_calls and finish_reason == "stop":
            finish_reason = "tool_calls"

        result = on_chunk(
            LLMStreamChunk(
                content="",
                done=True,
                finish_reason=finish_reason,
                tool_calls=tool_calls,
            )
        )
        if result is not None:
            await result

        return LLMResponse(
            content=full_content,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            finish_reason=finish_reason,
            latency_ms=int((time.time() - start) * 1000),
            model=request.model,
            provider=self.name,
            tool_calls=tool_calls,
        )

    async def generate_embedding(self, text: str, model: str) -> list[float]:
        client = self._assert_configured()
        response = await client.embeddings.create(model=model, input=text)
        return list(response.data[0].embedding)

    def calculate_cost(self, input_tokens: int, output_tokens: int, model: str) -> float:
        costs = MODEL_COSTS.get(model, {"input": 0.0, "output": 0.0})
        return (input_tokens / 1_000_000) * costs["input"] + (output_tokens / 1_000_000) * costs["output"]

    async def health_check(self, model: str) -> ProviderHealthResult:
        start = time.time()
        try:
            await self.generate(
                LLMRequest(model=model, messages=[{"role": "user", "content": "ping"}], max_tokens=5)
            )
            return ProviderHealthResult(
                provider=self.name,
                model=model,
                status="available",
                latency_ms=int((time.time() - start) * 1000),
            )
        except Exception as exc:
            logger.warn("openai_health_check_failed", err=str(exc), model=model)
            return ProviderHealthResult(
                provider=self.name,
                model=model,
                status="unavailable",
                latency_ms=int((time.time() - start) * 1000),
                error_message=str(exc),
            )
