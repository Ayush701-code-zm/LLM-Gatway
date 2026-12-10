"""Create LLM provider instances (platform env or workspace BYOK key)."""

from __future__ import annotations

from smartroute.providers.anthropic_provider import AnthropicProvider
from smartroute.providers.cohere_provider import CohereProvider
from smartroute.providers.google_provider import GoogleProvider
from smartroute.providers.interface import LLMProvider
from smartroute.providers.mistral_provider import MistralProvider
from smartroute.providers.ollama_provider import OllamaProvider
from smartroute.providers.openai_provider import OpenAIProvider
from smartroute.providers.registry import provider_registry

BYOK_PROVIDERS = frozenset({"OPENAI", "ANTHROPIC", "GOOGLE", "COHERE", "MISTRAL"})


def create_provider(name: str, api_key: str | None = None) -> LLMProvider:
    """Build a provider. When api_key is set, use BYOK; otherwise fall back to env/registry."""
    provider = name.upper()
    if provider == "OLLAMA":
        return OllamaProvider()
    if api_key:
        if provider == "OPENAI":
            return OpenAIProvider(api_key=api_key)
        if provider == "ANTHROPIC":
            return AnthropicProvider(api_key=api_key)
        if provider == "GOOGLE":
            return GoogleProvider(api_key=api_key)
        if provider == "COHERE":
            return CohereProvider(api_key=api_key)
        if provider == "MISTRAL":
            return MistralProvider(api_key=api_key)
        raise RuntimeError(f'BYOK is not supported for provider "{provider}"')
    return provider_registry.get(provider)


def mask_key_prefix(raw_key: str) -> str:
    key = raw_key.strip()
    if len(key) <= 8:
        return key[:2] + "…"
    return f"{key[:7]}…{key[-4:]}"
