"""LiteLLM-backed provider.

LiteLLM gives us a single API across OpenAI, Anthropic, Gemini, Ollama,
OpenRouter and more. It is an *optional* dependency: importing this module
without LiteLLM installed is fine; only instantiating/using the provider
raises a helpful error.
"""

from __future__ import annotations

from typing import Any, Iterable, Optional

from orchcli.providers.base import (
    AssistantResponse,
    Provider,
    ProviderError,
    ToolCall,
)

try:  # pragma: no cover - exercised only when litellm is installed
    import litellm  # type: ignore

    _LITELLM_AVAILABLE = True
    _IMPORT_ERROR: Optional[Exception] = None
except Exception as exc:  # noqa: BLE001
    litellm = None  # type: ignore
    _LITELLM_AVAILABLE = False
    _IMPORT_ERROR = exc


def litellm_available() -> bool:
    return _LITELLM_AVAILABLE


class LiteLLMProvider(Provider):
    """Adapter over ``litellm.completion``."""

    def __init__(
        self,
        model: str,
        *,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: Optional[int] = None,
        provider_name: str = "litellm",
    ) -> None:
        if not _LITELLM_AVAILABLE:
            raise ProviderError(
                "LiteLLM is not installed. Install LLM support with:\n"
                "  pip install 'orchcli[llm]'\n"
                f"(import error: {_IMPORT_ERROR})"
            )
        self.model = model
        self.name = provider_name
        self._api_key = api_key
        self._base_url = base_url
        self._temperature = temperature
        self._max_tokens = max_tokens

    def _common_kwargs(self, tools: Optional[Iterable[dict[str, Any]]]) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "temperature": self._temperature,
        }
        if self._api_key:
            kwargs["api_key"] = self._api_key
        if self._base_url:
            kwargs["api_base"] = self._base_url
        if self._max_tokens:
            kwargs["max_tokens"] = self._max_tokens
        tools_list = list(tools) if tools else []
        if tools_list:
            kwargs["tools"] = tools_list
            kwargs["tool_choice"] = "auto"
        return kwargs

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[Iterable[dict[str, Any]]] = None,
    ) -> AssistantResponse:
        kwargs = self._common_kwargs(tools)
        try:
            response = litellm.completion(messages=messages, **kwargs)  # type: ignore[union-attr]
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"LLM request failed: {exc}") from exc

        choice = response.choices[0]
        message = choice.message
        content = getattr(message, "content", "") or ""
        raw_tool_calls = getattr(message, "tool_calls", None) or []
        tool_calls = [ToolCall.from_raw(tc) for tc in raw_tool_calls]
        return AssistantResponse(content=content, tool_calls=tool_calls, raw=response)

    def stream(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[Iterable[dict[str, Any]]] = None,
    ) -> Iterable[str]:
        kwargs = self._common_kwargs(tools)
        kwargs["stream"] = True
        try:
            stream = litellm.completion(messages=messages, **kwargs)  # type: ignore[union-attr]
            for chunk in stream:
                delta = chunk.choices[0].delta
                piece = getattr(delta, "content", None)
                if piece:
                    yield piece
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"LLM stream failed: {exc}") from exc

    def chat_stream(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[Iterable[dict[str, Any]]] = None,
        on_text=None,
    ) -> AssistantResponse:
        """Stream tokens while accumulating content and tool calls."""
        kwargs = self._common_kwargs(tools)
        kwargs["stream"] = True
        content_parts: list[str] = []
        # Accumulate streamed tool-call fragments keyed by their index.
        tool_acc: dict[int, dict[str, Any]] = {}
        try:
            stream = litellm.completion(messages=messages, **kwargs)  # type: ignore[union-attr]
            for chunk in stream:
                choice = chunk.choices[0]
                delta = choice.delta
                piece = getattr(delta, "content", None)
                if piece:
                    content_parts.append(piece)
                    if on_text:
                        on_text(piece)
                for tc in getattr(delta, "tool_calls", None) or []:
                    idx = getattr(tc, "index", 0) or 0
                    slot = tool_acc.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                    if getattr(tc, "id", None):
                        slot["id"] = tc.id
                    fn = getattr(tc, "function", None)
                    if fn is not None:
                        if getattr(fn, "name", None):
                            slot["name"] = fn.name
                        if getattr(fn, "arguments", None):
                            slot["arguments"] += fn.arguments
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"LLM stream failed: {exc}") from exc

        tool_calls = [
            ToolCall.from_raw(
                {
                    "id": slot["id"],
                    "function": {"name": slot["name"], "arguments": slot["arguments"]},
                }
            )
            for _, slot in sorted(tool_acc.items())
            if slot["name"]
        ]
        return AssistantResponse(content="".join(content_parts), tool_calls=tool_calls)
