"""Provider abstraction.

A :class:`Provider` turns a list of chat messages (plus optional tool schemas)
into an :class:`AssistantResponse`. Concrete providers (LiteLLM-backed, or a
fake used in tests) implement :meth:`Provider.chat`. The message format mirrors
the OpenAI/LiteLLM convention so the LiteLLM provider is a thin adapter.
"""

from __future__ import annotations

import abc
import json
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Optional

TextCallback = Callable[[str], None]


# --------------------------------------------------------------------------- #
# Message / response types
# --------------------------------------------------------------------------- #
@dataclass
class ToolCall:
    """A model's request to invoke a tool."""

    id: str
    name: str
    arguments: dict[str, Any]

    @classmethod
    def from_raw(cls, raw: Any) -> "ToolCall":
        """Parse a LiteLLM/OpenAI tool-call object or dict."""
        if isinstance(raw, dict):
            fn = raw.get("function", {})
            call_id = raw.get("id", "")
            name = fn.get("name", "")
            args = fn.get("arguments", "{}")
        else:  # SDK object
            fn = raw.function
            call_id = getattr(raw, "id", "")
            name = fn.name
            args = fn.arguments
        if isinstance(args, str):
            try:
                args = json.loads(args) if args else {}
            except json.JSONDecodeError:
                args = {"_raw": args}
        return cls(id=call_id, name=name, arguments=args or {})


@dataclass
class AssistantResponse:
    """The model's reply for one turn."""

    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    raw: Any = None

    @property
    def has_tool_calls(self) -> bool:
        return bool(self.tool_calls)


def system_message(content: str) -> dict[str, Any]:
    return {"role": "system", "content": content}


def user_message(content: str) -> dict[str, Any]:
    return {"role": "user", "content": content}


def assistant_message(response: AssistantResponse) -> dict[str, Any]:
    """Convert an AssistantResponse back into a message dict for history."""
    msg: dict[str, Any] = {"role": "assistant", "content": response.content or ""}
    if response.tool_calls:
        msg["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
            }
            for tc in response.tool_calls
        ]
    return msg


def tool_message(tool_call_id: str, name: str, content: str) -> dict[str, Any]:
    return {
        "role": "tool",
        "tool_call_id": tool_call_id,
        "name": name,
        "content": content,
    }


# --------------------------------------------------------------------------- #
# Provider interface
# --------------------------------------------------------------------------- #
class ProviderError(Exception):
    """Raised when a provider cannot fulfil a request."""


class Provider(abc.ABC):
    """Abstract chat-completion provider."""

    name: str = "provider"

    @abc.abstractmethod
    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[Iterable[dict[str, Any]]] = None,
    ) -> AssistantResponse:
        """Return the assistant's response for the given conversation."""

    def stream(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[Iterable[dict[str, Any]]] = None,
    ) -> Iterable[str]:
        """Yield content chunks. Default implementation is non-streaming."""
        response = self.chat(messages, tools)
        if response.content:
            yield response.content

    def chat_stream(
        self,
        messages: list[dict[str, Any]],
        tools: Optional[Iterable[dict[str, Any]]] = None,
        on_text: Optional["TextCallback"] = None,
    ) -> AssistantResponse:
        """Stream text chunks via ``on_text`` and return the full response.

        The default implementation is non-streaming (it calls :meth:`chat` and
        emits the content in one chunk). Providers may override for true
        token streaming.
        """
        response = self.chat(messages, tools)
        if on_text and response.content:
            on_text(response.content)
        return response
