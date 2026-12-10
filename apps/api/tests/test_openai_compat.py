"""Unit tests for OpenAI Chat Completions adapters."""

from __future__ import annotations

from smartroute.lib.chat_messages import build_llm_messages, request_has_tools, request_has_vision
from smartroute.lib.openai_compat import (
    OpenAIChatCompletionRequest,
    OpenAIChatMessage,
    completion_id,
    to_chat_request,
    to_openai_response,
)


def test_to_chat_request_simple_user_message() -> None:
    body = OpenAIChatCompletionRequest(
        model="auto",
        messages=[
            OpenAIChatMessage(role="system", content="Be brief."),
            OpenAIChatMessage(role="user", content="Hello"),
        ],
        max_tokens=64,
        temperature=0.2,
    )
    chat = to_chat_request(body)
    assert chat.messages is not None and len(chat.messages) == 2
    assert chat.messages[0].role == "system"
    assert chat.messages[1].content == "Hello"
    assert "Hello" in (chat.message or "")
    assert chat.model == "auto"
    assert chat.max_tokens == 64
    assert chat.temperature == 0.2


def test_to_chat_request_multi_turn_transcript() -> None:
    body = OpenAIChatCompletionRequest(
        messages=[
            OpenAIChatMessage(role="user", content="Hi"),
            OpenAIChatMessage(role="assistant", content="Hello"),
            OpenAIChatMessage(role="user", content="How are you?"),
        ]
    )
    chat = to_chat_request(body)
    assert chat.messages is not None and len(chat.messages) == 3
    assert "Hi" in (chat.message or "")
    assert "How are you?" in (chat.message or "")
    llm = build_llm_messages(chat)
    assert [m.role for m in llm] == ["user", "assistant", "user"]


def test_to_chat_request_tools_and_vision() -> None:
    body = OpenAIChatCompletionRequest(
        model="gpt-4o-mini",
        messages=[
            OpenAIChatMessage(
                role="user",
                content=[
                    {"type": "text", "text": "Describe"},
                    {"type": "image_url", "image_url": {"url": "https://example.com/a.png"}},
                ],
            )
        ],
        tools=[
            {
                "type": "function",
                "function": {
                    "name": "lookup",
                    "parameters": {"type": "object", "properties": {}},
                },
            }
        ],
        tool_choice="auto",
    )
    chat = to_chat_request(body)
    assert request_has_tools(chat)
    assert request_has_vision(chat)
    assert chat.tool_choice == "auto"
    llm = build_llm_messages(chat)
    assert isinstance(llm[0].content, list)


def test_to_openai_response_shape() -> None:
    payload = {
        "requestId": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
        "model": "llama3.2:3b",
        "message": "Four",
        "finishReason": "stop",
        "usage": {"inputTokens": 3, "outputTokens": 1, "totalTokens": 4},
    }
    out = to_openai_response(payload, created=1)
    assert out["object"] == "chat.completion"
    assert out["id"].startswith("chatcmpl-")
    assert out["choices"][0]["message"]["content"] == "Four"
    assert out["usage"]["total_tokens"] == 4
    assert completion_id(payload["requestId"]) == out["id"]


def test_to_openai_response_tool_calls() -> None:
    payload = {
        "requestId": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
        "model": "gpt-4o-mini",
        "message": "",
        "finishReason": "stop",
        "usage": {"inputTokens": 10, "outputTokens": 5, "totalTokens": 15},
        "toolCalls": [
            {
                "id": "call_1",
                "type": "function",
                "function": {"name": "lookup", "arguments": "{}"},
            }
        ],
    }
    out = to_openai_response(payload, created=1)
    assert out["choices"][0]["finish_reason"] == "tool_calls"
    assert out["choices"][0]["message"]["tool_calls"][0]["id"] == "call_1"
