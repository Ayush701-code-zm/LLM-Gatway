"""OpenAI Chat Completions request/response adapters for SmartRoute gateway."""

from __future__ import annotations

import time
from typing import Any

from pydantic import BaseModel, Field

from smartroute.errors import AppError
from smartroute.lib.chat_messages import extract_text
from smartroute.shared.schemas import ChatMessage, ChatRequest


class OpenAIChatMessage(BaseModel):
    role: str
    content: str | list[dict[str, Any]] | None = None
    name: str | None = None
    tool_call_id: str | None = None
    tool_calls: list[dict[str, Any]] | None = None

    model_config = {"extra": "allow"}


class OpenAIChatCompletionRequest(BaseModel):
    model: str = "auto"
    messages: list[OpenAIChatMessage] = Field(min_length=1)
    stream: bool = False
    max_tokens: int | None = Field(default=None, ge=1, le=32000)
    temperature: float | None = Field(default=None, ge=0, le=2)
    tools: list[dict[str, Any]] | None = None
    tool_choice: str | dict[str, Any] | None = None
    user: str | None = None
    metadata: dict[str, str] | None = None

    model_config = {"extra": "allow"}


def to_chat_request(body: OpenAIChatCompletionRequest) -> ChatRequest:
    if not body.messages:
        raise AppError.bad_request("messages is required")

    chat_messages: list[ChatMessage] = []
    for msg in body.messages:
        chat_messages.append(
            ChatMessage(
                role=msg.role,
                content=msg.content,
                name=msg.name,
                toolCallId=msg.tool_call_id,
                toolCalls=msg.tool_calls,
            )
        )

    # Keep a flattened message for prompt-guard / complexity fallbacks
    flat_parts = [extract_text(m.content) for m in body.messages if extract_text(m.content)]
    flat = "\n".join(flat_parts)[:32000] or " "

    return ChatRequest(
        message=flat,
        model=body.model or "auto",
        stream=body.stream,
        maxTokens=body.max_tokens,
        temperature=body.temperature,
        metadata=body.metadata,
        messages=chat_messages,
        tools=body.tools,
        toolChoice=body.tool_choice,
    )


def completion_id(request_id: str) -> str:
    cleaned = request_id.replace("-", "")[:24] or "0"
    return f"chatcmpl-{cleaned}"


def to_openai_response(gateway_payload: dict[str, Any], *, created: int | None = None) -> dict[str, Any]:
    request_id = str(gateway_payload.get("requestId") or "")
    model = str(gateway_payload.get("model") or "auto")
    message = gateway_payload.get("message")
    finish = str(gateway_payload.get("finishReason") or "stop")
    usage = gateway_payload.get("usage") or {}
    tool_calls = gateway_payload.get("toolCalls")

    assistant_message: dict[str, Any] = {
        "role": "assistant",
        "content": message if isinstance(message, str) else (message or None),
    }
    if tool_calls:
        assistant_message["tool_calls"] = tool_calls
        if finish in ("stop", "cache"):
            finish = "tool_calls"

    return {
        "id": completion_id(request_id),
        "object": "chat.completion",
        "created": created if created is not None else int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": assistant_message,
                "finish_reason": "stop" if finish == "cache" else finish,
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
    tool_calls: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    delta: dict[str, Any] = {}
    if role is not None:
        delta["role"] = role
    if content is not None:
        delta["content"] = content
    if tool_calls is not None:
        delta["tool_calls"] = tool_calls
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
    if gateway_payload.get("toolCalls"):
        headers["X-Tool-Calls"] = "true"
    return headers
