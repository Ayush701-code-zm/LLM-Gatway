"""OpenAI-compatible Chat Completions API — POST /v1/chat/completions."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, StreamingResponse

from smartroute.errors import AppError
from smartroute.lib.openai_compat import (
    OpenAIChatCompletionRequest,
    openai_stream_chunk,
    smartroute_headers,
    to_chat_request,
    to_openai_response,
)
from smartroute.middleware.gateway import (
    attach_rate_limit_headers,
    check_idempotency,
    check_prompt_guard,
    redact_output,
)
from smartroute.routes.deps import get_repository, require_scope
from smartroute.services.gateway_service import GatewayOptions, StreamHandlers, gateway_service
from smartroute.types.gateway import GatewayRequestState

router = APIRouter(prefix="/v1", tags=["openai-compatible"])


def _openai_error(status: int, code: str, message: str, request_id: str | None = None) -> JSONResponse:
    payload: dict[str, Any] = {
        "error": {
            "message": message,
            "type": code.lower(),
            "code": code,
        }
    }
    if request_id:
        payload["error"]["param"] = None
    response = JSONResponse(status_code=status, content=payload)
    if request_id:
        response.headers["X-Request-ID"] = request_id
    return response


@router.post("/chat/completions")
async def chat_completions(
    request: Request,
    body: OpenAIChatCompletionRequest,
    state: Annotated[GatewayRequestState, Depends(require_scope("chat:write"))],
    repo=Depends(get_repository),
):
    try:
        chat_body = to_chat_request(body)
    except AppError as err:
        return _openai_error(err.status_code, err.code, err.message, state.request_id)

    guard_response = await check_prompt_guard(
        chat_body.model_dump(by_alias=True),
        state.api_key.workspace_id,
        state.request_id,
    )
    if guard_response:
        # Rewrite SmartRoute envelope to OpenAI error shape
        try:
            data = json.loads(guard_response.body.decode())
            err = (data or {}).get("error") or {}
            return _openai_error(
                guard_response.status_code,
                err.get("code") or "PROMPT_BLOCKED",
                err.get("message") or "Request blocked",
                state.request_id,
            )
        except Exception:
            return guard_response

    idempotent = await check_idempotency(request, state.api_key.workspace_id, state.request_id)
    if idempotent:
        return idempotent

    if body.stream:
        return await _stream_completions(request, chat_body, state, repo)

    rate_limit_holder: dict[str, Any] = {}

    def on_rate_limit(info) -> None:
        rate_limit_holder["info"] = info

    try:
        response_data = await gateway_service.process_chat(
            chat_body,
            GatewayOptions(
                request_id=state.request_id,
                trace_id=state.trace_id,
                api_key=state.api_key,
                on_rate_limit=on_rate_limit,
            ),
            repo,
        )
    except AppError as err:
        response = _openai_error(err.status_code, err.code, err.message, state.request_id)
        if err.status_code == 429 and err.details and isinstance(err.details, dict):
            retry_after = err.details.get("retryAfter")
            if retry_after is not None:
                response.headers["Retry-After"] = str(retry_after)
        return response

    openai_body = to_openai_response(response_data)
    try:
        content = openai_body["choices"][0]["message"]["content"]
        if isinstance(content, str):
            redacted, _labels = redact_output(content)
            openai_body["choices"][0]["message"]["content"] = redacted
    except Exception:
        pass
    response = JSONResponse(status_code=200, content=openai_body)
    for key, value in smartroute_headers(response_data).items():
        response.headers[key] = value
    attach_rate_limit_headers(response, rate_limit_holder.get("info"))

    redis_key = getattr(request.state, "idempotency_redis_key", None)
    if redis_key:
        from smartroute.redis_client import get_redis

        try:
            await get_redis().set(
                redis_key,
                json.dumps({"status": 200, "body": openai_body, "requestId": state.request_id}),
                ex=86400,
            )
        except Exception:
            pass

    return response


async def _stream_completions(
    request: Request,
    chat_body,
    state: GatewayRequestState,
    repo,
) -> StreamingResponse:
    created = int(time.time())
    model_holder = {"model": chat_body.model or "auto"}

    async def event_generator():
        queue: asyncio.Queue[str | None] = asyncio.Queue()

        def send(data: dict[str, Any] | str) -> str:
            if isinstance(data, str):
                return f"data: {data}\n\n"
            return f"data: {json.dumps(data)}\n\n"

        async def emit_routing(data: dict[str, Any]) -> None:
            if data.get("model"):
                model_holder["model"] = str(data["model"])

        async def emit_delta(content: str) -> None:
            await queue.put(
                send(
                    openai_stream_chunk(
                        request_id=state.request_id,
                        model=model_holder["model"],
                        created=created,
                        content=content,
                    )
                )
            )

        async def run_gateway() -> None:
            try:
                # First chunk announces assistant role (OpenAI convention)
                await queue.put(
                    send(
                        openai_stream_chunk(
                            request_id=state.request_id,
                            model=model_holder["model"],
                            created=created,
                            role="assistant",
                            content="",
                        )
                    )
                )
                done = await gateway_service.process_chat_stream(
                    chat_body,
                    GatewayOptions(
                        request_id=state.request_id,
                        trace_id=state.trace_id,
                        api_key=state.api_key,
                        on_rate_limit=lambda _info: None,
                    ),
                    StreamHandlers(on_routing=emit_routing, on_delta=emit_delta),
                    repo,
                )
                if done.routing.get("model"):
                    model_holder["model"] = str(done.routing["model"])
                if done.tool_calls:
                    await queue.put(
                        send(
                            openai_stream_chunk(
                                request_id=state.request_id,
                                model=model_holder["model"],
                                created=created,
                                tool_calls=done.tool_calls,
                            )
                        )
                    )
                finish = done.finish_reason if done.finish_reason != "cache" else "stop"
                await queue.put(
                    send(
                        openai_stream_chunk(
                            request_id=state.request_id,
                            model=model_holder["model"],
                            created=created,
                            finish_reason=finish,
                        )
                    )
                )
                await queue.put(send("[DONE]"))
            except AppError as err:
                await queue.put(
                    send(
                        {
                            "error": {
                                "message": err.message,
                                "type": err.code.lower(),
                                "code": err.code,
                            }
                        }
                    )
                )
            except Exception as err:
                await queue.put(
                    send(
                        {
                            "error": {
                                "message": str(err),
                                "type": "stream_error",
                                "code": "STREAM_ERROR",
                            }
                        }
                    )
                )
            finally:
                await queue.put(None)

        task = asyncio.create_task(run_gateway())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield item
        finally:
            await task

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "X-Request-ID": state.request_id,
            "X-Trace-ID": state.trace_id,
        },
    )
