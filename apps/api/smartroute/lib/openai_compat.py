"""OpenAI Chat Completions request/response adapters for SmartRoute gateway."""

from __future__ import annotations

import time
from typing import Any

from pydantic import BaseModel, Field

from smartroute.errors import AppError
from smartroute.shared.schemas import ChatRequest


class OpenAIChatMessage(BaseModel):
    role: str
    content: str | list[dict[str, Any]] | None = None
    name: str | None = None


class OpenAIChatCompletionRequest(BaseModel):
    model: str = "auto"
    messages: list[OpenAIChatMessage] = Field(min_length=1)
    stream: bool = False
    max_tokens: int | None = Field(default=None, ge=1, le=32000)
    temperature: float | None = Field(default=None, ge=0, le=2)
    user: str | None = None
    metadata: dict[str, str] | None = None


def _extract_text(content: str | list[dict[str, Any]] | None) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    parts: list[str] = []
    for item in content:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "text" and isinstance(item.get("text"), str):
            parts.append(item["text"])
        elif isinstance(item.get("text"), str):
            parts.append(item["text"])
    return "\n".join(parts)


def to_chat_request(body: OpenAIChatCompletionRequest) -> ChatRequest:
    systems: list[str] = []
    turns: list[tuple[str, str]] = []

    for msg in body.messages:
        role = (msg.role or "").lower()
        text = _extract_text(msg.content).strip()
        if not text:
            continue
        if role == "system":
            systems.append(text)
        elif role in ("user", "assistant"):
            turns.append((role, text))
        elif role == "tool":
            turns.append(("user", f"[tool]: {text}"))

    if not turns:
        raise AppError.bad_request("At least one user or assistant message is required")

    if len(turns) == 1 and turns[0][0] == "user":
        message = turns[0][1]
    else:
        message = "\n".join(f"{role.capitalize()}: {text}" for role, text in turns)

    return ChatRequest(
        message=message,
        systemPrompt="\n\n".join(systems) if systems else None,
        model=body.model or "auto",
        stream=body.stream,
        maxTokens=body.max_tokens,
        temperature=body.temperature,
        metadata=body.metadata,
    )


def completion_id(request_id: str) -> str:
    cleaned = request_id.replace("-", "")[:24] or "0"
    return f"chatcmpl-{cleaned}"


def to_openai_response(gateway_payload: dict[str, Any], *, created: int | None = None) -> dict[str, Any]:
    request_id = str(gateway_payload.get("requestId") or "")
    model = str(gateway_payload.get("model") or "auto")
    message = str(gateway_payload.get("message") or "")
    finish = str(gateway_payload.get("finishReason") or "stop")
    usage = gateway_payload.get("usage") or {}
    return {
        "id": completion_id(request_id),
        "object": "chat.completion",
        "created": created if created is not None else int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": message},
                "finish_reason": finish if finish != "cache" else "stop",
            }
        ],
        "usage": {
            "prompt_tokens": int(usage.get("inputTokens") or 0),
            "completion_tokens": int(usage.get("outputTokens") or 0),
            "total_tokens": int(usage.get("totalTokens") or 0),
        },
    }


def openai_stream_chunk(
    *,
    request_id: str,
    model: str,
    created: int,
    content: str | None = None,
    finish_reason: str | None = None,
    role: str | None = None,
) -> dict[str, Any]:
    delta: dict[str, Any] = {}
    if role is not None:
        delta["role"] = role
    if content is not None:
        delta["content"] = content
    return {
        "id": completion_id(request_id),
        "object": "chat.completion.chunk",
        "created": created,
        "model": model,
        "choices": [
            {
                "index": 0,
                "delta": delta,
                "finish_reason": finish_reason,
            }
        ],
    }


def smartroute_headers(gateway_payload: dict[str, Any]) -> dict[str, str]:
    headers: dict[str, str] = {}
    if gateway_payload.get("requestId"):
        headers["X-Request-ID"] = str(gateway_payload["requestId"])
    if gateway_payload.get("traceId"):
        headers["X-Trace-ID"] = str(gateway_payload["traceId"])
    if gateway_payload.get("provider"):
        headers["X-Provider"] = str(gateway_payload["provider"])
    if gateway_payload.get("model"):
        headers["X-Model"] = str(gateway_payload["model"])
    perf = gateway_payload.get("performance") or {}
    if "cacheHit" in perf:
        headers["X-Cache-Hit"] = "true" if perf.get("cacheHit") else "false"
    cost = gateway_payload.get("cost") or {}
    if "actualUsd" in cost:
        headers["X-Cost-Actual-USD"] = f"{float(cost['actualUsd']):.8f}"
    if "savingsUsd" in cost:
        headers["X-Cost-Savings-USD"] = f"{float(cost['savingsUsd']):.8f}"
    routing = gateway_payload.get("routing") or {}
    if routing.get("strategy"):
        headers["X-Routing-Strategy"] = str(routing["strategy"])
    if routing.get("complexityLevel"):
        headers["X-Complexity-Level"] = str(routing["complexityLevel"])
    return headers
