"""Virtual-key policy helpers — allowlists, per-key rate/budget."""

from __future__ import annotations

import time
from typing import Any

from smartroute.config.logger import logger
from smartroute.config.metrics import rate_limited_requests_total
from smartroute.errors import AppError
from smartroute.redis_client import get_redis
from smartroute.types.gateway import ApiKeyContext

REDIS_PREFIX = "vk:"


def normalize_allowlist(values: list[str] | None, *, uppercase: bool = False) -> list[str] | None:
    """Empty/None → unrestricted (None)."""
    if not values:
        return None
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in values:
        item = str(raw).strip()
        if not item:
            continue
        key = item.upper() if uppercase else item
        if key not in seen:
            seen.add(key)
            cleaned.append(key)
    return cleaned or None


def api_key_from_record(api_key: Any) -> ApiKeyContext:
    meta = getattr(api_key, "metadata_", None)
    if meta is not None and not isinstance(meta, dict):
        meta = None
    return ApiKeyContext(
        id=api_key.id,
        workspace_id=api_key.workspace_id,
        scopes=list(api_key.scopes or []),
        rate_limit_rpm=api_key.rate_limit_rpm,
        rate_limit_tpm=api_key.rate_limit_tpm,
        allowed_models=normalize_allowlist(list(api_key.allowed_models or [])),
        allowed_providers=normalize_allowlist(
            list(api_key.allowed_providers or []), uppercase=True
        ),
        budget_limit_usd=float(api_key.budget_limit_usd) if api_key.budget_limit_usd is not None else None,
        metadata=meta,
    )


def assert_model_allowed(ctx: ApiKeyContext, *, provider: str, model_id: str) -> None:
    if ctx.allowed_providers and provider.upper() not in {p.upper() for p in ctx.allowed_providers}:
        raise AppError.key_policy_violated(
            f'API key policy blocks provider "{provider}"',
            {"allowedProviders": ctx.allowed_providers, "provider": provider},
        )
    if ctx.allowed_models:
        allowed = set(ctx.allowed_models)
        if model_id not in allowed and f"{provider}/{model_id}" not in allowed:
            raise AppError.key_policy_violated(
                f'API key policy blocks model "{model_id}"',
                {"allowedModels": ctx.allowed_models, "model": model_id},
            )


def assert_requested_model_allowed(ctx: ApiKeyContext, requested_model: str) -> None:
    if not requested_model or requested_model == "auto":
        return
    if ctx.allowed_models and requested_model not in ctx.allowed_models:
        # Also accept provider/model form if allowlist has bare model ids
        bare = requested_model.split("/")[-1]
        if requested_model not in ctx.allowed_models and bare not in ctx.allowed_models:
            raise AppError.key_policy_violated(
                f'Requested model "{requested_model}" is not allowed for this API key',
                {"allowedModels": ctx.allowed_models},
            )


class KeyPolicyEngine:
    async def check_rate_limits(self, ctx: ApiKeyContext) -> None:
        if ctx.rate_limit_rpm is None and ctx.rate_limit_tpm is None:
            return
        redis = get_redis()
        now_ms = int(time.time() * 1000)
        minute_window = now_ms // 60_000

        if ctx.rate_limit_rpm is not None:
            rpm_key = f"{REDIS_PREFIX}rpm:{ctx.id}:{minute_window}"
            async with redis.pipeline(transaction=True) as pipe:
                pipe.incr(rpm_key)
                pipe.expire(rpm_key, 120)
                results = await pipe.execute()
            current = int(results[0])
            if current > ctx.rate_limit_rpm:
                rate_limited_requests_total.labels(workspace_id=ctx.workspace_id, reason="key_rpm").inc()
                logger.warn(
                    "key_rate_limit_exceeded_rpm",
                    api_key_id=ctx.id,
                    current=current,
                    limit=ctx.rate_limit_rpm,
                )
                reset = (minute_window + 1) * 60
                raise AppError.rate_limit_exceeded(reset - int(time.time()))

    async def check_token_limit(self, ctx: ApiKeyContext, estimated_tokens: int) -> None:
        if ctx.rate_limit_tpm is None:
            return
        redis = get_redis()
        now_ms = int(time.time() * 1000)
        minute_window = now_ms // 60_000
        tpm_key = f"{REDIS_PREFIX}tpm:{ctx.id}:{minute_window}"
        async with redis.pipeline(transaction=True) as pipe:
            pipe.incrby(tpm_key, estimated_tokens)
            pipe.expire(tpm_key, 120)
            results = await pipe.execute()
        current = int(results[0])
        if current > ctx.rate_limit_tpm:
            rate_limited_requests_total.labels(workspace_id=ctx.workspace_id, reason="key_tpm").inc()
            logger.warn(
                "key_rate_limit_exceeded_tpm",
                api_key_id=ctx.id,
                current=current,
                limit=ctx.rate_limit_tpm,
            )
            reset = (minute_window + 1) * 60
            raise AppError.rate_limit_exceeded(reset - int(time.time()))

    async def check_budget(self, ctx: ApiKeyContext, estimated_cost_usd: float = 0.0) -> None:
        if ctx.budget_limit_usd is None:
            return
        redis = get_redis()
        spend_key = f"{REDIS_PREFIX}spend:{ctx.id}"
        raw = await redis.get(spend_key)
        current = float(raw or 0)
        if current + estimated_cost_usd >= ctx.budget_limit_usd:
            logger.warn(
                "key_budget_exceeded",
                api_key_id=ctx.id,
                spend=current,
                limit=ctx.budget_limit_usd,
            )
            raise AppError.budget_exceeded(
                f"API key budget exhausted (${ctx.budget_limit_usd:.2f} limit)",
            )

    async def record_spend(self, ctx: ApiKeyContext, cost_usd: float) -> None:
        if ctx.budget_limit_usd is None or cost_usd <= 0:
            return
        redis = get_redis()
        spend_key = f"{REDIS_PREFIX}spend:{ctx.id}"
        async with redis.pipeline(transaction=True) as pipe:
            pipe.incrbyfloat(spend_key, cost_usd)
            pipe.persist(spend_key)  # lifetime total until key revoked/rotated
            await pipe.execute()

    async def get_spend(self, api_key_id: str) -> float:
        redis = get_redis()
        raw = await redis.get(f"{REDIS_PREFIX}spend:{api_key_id}")
        return float(raw or 0)


key_policy_engine = KeyPolicyEngine()
