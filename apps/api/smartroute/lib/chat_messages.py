"""Build provider LLM messages from ChatRequest (text, tools, vision)."""

from __future__ import annotations

from typing import Any

from smartroute.shared.schemas import ChatMessage, ChatRequest
from smartroute.types.gateway import LLMMessage


def _part_to_dict(part: Any) -> dict[str, Any]:
    if isinstance(part, dict):
        return part
    data = part.model_dump(by_alias=True, exclude_none=True) if hasattr(part, "model_dump") else {}
    # Normalize imageUrl -> OpenAI image_url
    if "imageUrl" in data and "image_url" not in data:
        data["image_url"] = data.pop("imageUrl")
    return data


def content_has_images(content: Any) -> bool:
    if isinstance(content, list):
        for part in content:
            d = _part_to_dict(part)
            if d.get("type") == "image_url" or d.get("image_url"):
                return True
    return False


def request_has_vision(request: ChatRequest) -> bool:
    if request.images:
        return True
    if request.messages:
        for msg in request.messages:
            if content_has_images(msg.content):
                return True
    return False


def request_has_tools(request: ChatRequest) -> bool:
    return bool(request.tools)


def prompt_text_for_cache(request: ChatRequest) -> str:
    """Flatten request to a text prompt for semantic cache / complexity scoring."""
    if request.messages:
        parts: list[str] = []
        for msg in request.messages:
            text = extract_text(msg.content)
            if text:
                parts.append(f"{msg.role}: {text}")
        return "\n".join(parts) or (request.message or "")
    base = request.message or ""
    if request.images:
        base = f"{base}\n[images:{len(request.images)}]"
    return base


def extract_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        texts: list[str] = []
        for part in content:
            d = _part_to_dict(part)
            if d.get("type") == "text" and isinstance(d.get("text"), str):
                texts.append(d["text"])
            elif isinstance(d.get("text"), str):
                texts.append(d["text"])
        return "\n".join(texts)
    return str(content)


def normalize_content(content: Any) -> str | list[dict[str, Any]]:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return [_part_to_dict(p) for p in content]
    return str(content)


def build_llm_messages(request: ChatRequest) -> list[LLMMessage]:
    if request.messages:
        out: list[LLMMessage] = []
        for msg in request.messages:
            role = (msg.role or "user").lower()
            if role not in ("system", "user", "assistant", "tool"):
                role = "user"
            out.append(
                LLMMessage(
                    role=role,  # type: ignore[arg-type]
                    content=normalize_content(msg.content),
                    name=msg.name,
                    tool_call_id=msg.tool_call_id,
                    tool_calls=msg.tool_calls,
                )
            )
        return out

    messages: list[LLMMessage] = []
    if request.system_prompt:
        messages.append(LLMMessage(role="system", content=request.system_prompt))

    user_content: str | list[dict[str, Any]]
    text = (request.message or "").strip()
    if request.images:
        parts: list[dict[str, Any]] = []
        if text:
            parts.append({"type": "text", "text": text})
        for url in request.images:
            parts.append({"type": "image_url", "image_url": {"url": url}})
        user_content = parts
    else:
        user_content = text
    messages.append(LLMMessage(role="user", content=user_content))
    return messages


def openai_message_dicts(messages: list[LLMMessage]) -> list[dict[str, Any]]:
    """Serialize LLM messages for OpenAI-compatible APIs."""
    payload: list[dict[str, Any]] = []
    for msg in messages:
        item: dict[str, Any] = {"role": msg.role, "content": msg.content}
        if msg.name:
            item["name"] = msg.name
        if msg.tool_call_id:
            item["tool_call_id"] = msg.tool_call_id
        if msg.tool_calls:
            item["tool_calls"] = msg.tool_calls
        payload.append(item)
    return payload


def text_only_fallback(messages: list[LLMMessage]) -> list[dict[str, str]]:
    """Providers without vision: flatten to role/content strings."""
    out: list[dict[str, str]] = []
    for msg in messages:
        text = extract_text(msg.content)
        if content_has_images(msg.content):
            text = (text + "\n[image attached]").strip()
        if msg.role == "tool":
            out.append({"role": "user", "content": f"[tool {msg.tool_call_id or ''}]: {text}"})
        elif msg.role in ("system", "user", "assistant"):
            out.append({"role": msg.role, "content": text})
    return out
