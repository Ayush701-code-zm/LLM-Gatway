"""Unit tests for OpenAI Chat Completions adapters."""

from __future__ import annotations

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
    assert chat.message == "Hello"
    assert chat.system_prompt == "Be brief."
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
    assert "User: Hi" in chat.message
    assert "Assistant: Hello" in chat.message
    assert "User: How are you?" in chat.message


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
