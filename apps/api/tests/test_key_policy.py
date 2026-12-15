"""Unit tests for virtual-key policy helpers."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from smartroute.engines.key_policy import (
    api_key_from_record,
    assert_model_allowed,
    assert_requested_model_allowed,
    normalize_allowlist,
)
from smartroute.errors import AppError


def test_normalize_allowlist_empty_is_unrestricted() -> None:
    assert normalize_allowlist(None) is None
    assert normalize_allowlist([]) is None
    assert normalize_allowlist(["", "  "]) is None


def test_normalize_providers_uppercases() -> None:
    assert normalize_allowlist(["openai", "Anthropic"], uppercase=True) == ["OPENAI", "ANTHROPIC"]


def test_api_key_from_record() -> None:
    record = SimpleNamespace(
        id="k1",
        workspace_id="w1",
        scopes=["chat:write"],
        rate_limit_rpm=10,
        rate_limit_tpm=None,
        allowed_models=["gpt-4o-mini"],
        allowed_providers=["openai"],
        budget_limit_usd=5.5,
        metadata_={"env": "dev"},
    )
    ctx = api_key_from_record(record)
    assert ctx.allowed_providers == ["OPENAI"]
    assert ctx.allowed_models == ["gpt-4o-mini"]
    assert ctx.budget_limit_usd == 5.5
    assert ctx.metadata == {"env": "dev"}


def test_assert_model_allowed_blocks_provider() -> None:
    ctx = api_key_from_record(
        SimpleNamespace(
            id="k1",
            workspace_id="w1",
            scopes=[],
            rate_limit_rpm=None,
            rate_limit_tpm=None,
            allowed_models=[],
            allowed_providers=["OPENAI"],
            budget_limit_usd=None,
            metadata_=None,
        )
    )
    with pytest.raises(AppError) as exc:
        assert_model_allowed(ctx, provider="ANTHROPIC", model_id="claude-opus-4-5")
    assert exc.value.code == "KEY_POLICY_VIOLATED"


def test_assert_requested_model_allowed() -> None:
    ctx = api_key_from_record(
        SimpleNamespace(
            id="k1",
            workspace_id="w1",
            scopes=[],
            rate_limit_rpm=None,
            rate_limit_tpm=None,
            allowed_models=["gpt-4o-mini"],
            allowed_providers=[],
            budget_limit_usd=None,
            metadata_=None,
        )
    )
    assert_requested_model_allowed(ctx, "auto")
    assert_requested_model_allowed(ctx, "gpt-4o-mini")
    with pytest.raises(AppError):
        assert_requested_model_allowed(ctx, "gpt-4o")
