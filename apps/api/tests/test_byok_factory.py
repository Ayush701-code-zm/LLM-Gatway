"""BYOK helper unit tests."""

from __future__ import annotations

from smartroute.providers.factory import BYOK_PROVIDERS, create_provider, mask_key_prefix


def test_mask_key_prefix() -> None:
    assert "…" in mask_key_prefix("sk-proj-abcdefghijklmnopqrstuvwxyz")
    assert mask_key_prefix("sk-proj-abcdefghijklmnopqrstuvwxyz").startswith("sk-proj")


def test_byok_providers_exclude_ollama() -> None:
    assert "OLLAMA" not in BYOK_PROVIDERS
    assert "OPENAI" in BYOK_PROVIDERS


def test_create_openai_with_override_key() -> None:
    provider = create_provider("OPENAI", api_key="sk-test-real-looking-key-12345678")
    assert provider.is_configured
    assert provider.name == "OPENAI"
