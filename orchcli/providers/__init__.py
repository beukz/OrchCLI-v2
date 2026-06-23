"""LLM provider abstraction layer."""

from __future__ import annotations

from orchcli.config.settings import Settings
from orchcli.providers.base import (
    AssistantResponse,
    Provider,
    ProviderError,
    ToolCall,
    assistant_message,
    system_message,
    tool_message,
    user_message,
)

__all__ = [
    "Provider",
    "ProviderError",
    "AssistantResponse",
    "ToolCall",
    "system_message",
    "user_message",
    "assistant_message",
    "tool_message",
    "build_provider",
    "litellm_available",
]


def litellm_available() -> bool:
    """Return True when the optional LiteLLM dependency is importable."""
    from orchcli.providers.litellm_provider import litellm_available as _avail

    return _avail()


def build_provider(settings: Settings) -> Provider:
    """Create a configured provider from settings.

    Raises :class:`ProviderError` (with install guidance) if LiteLLM is missing.
    """
    from orchcli.providers.litellm_provider import LiteLLMProvider

    spec = settings.provider_spec()
    if spec.requires_api_key and not settings.api_key():
        raise ProviderError(
            f"No API key found for provider '{settings.provider}'. "
            f"Set the {spec.api_key_env} environment variable."
        )
    return LiteLLMProvider(
        model=settings.qualified_model(),
        api_key=settings.api_key(),
        base_url=settings.base_url(),
        temperature=settings.temperature,
        max_tokens=settings.max_tokens,
        provider_name=settings.provider,
    )
