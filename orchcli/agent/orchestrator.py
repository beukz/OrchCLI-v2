"""The agent loop.

The orchestrator drives the classic tool-calling cycle:

    user request -> model -> (optional) tool calls -> tool results -> model -> ...

until the model returns a final answer with no further tool calls (or the
iteration budget is exhausted). It emits :class:`AgentEvent` objects so a UI can
render streaming progress, tool calls, and results without the agent knowing
anything about presentation.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Any, Callable, Optional

from orchcli.agent.memory import Conversation
from orchcli.providers.base import (
    Provider,
    assistant_message,
    tool_message,
    user_message,
)
from orchcli.tools.base import ApprovalCallback, ToolRegistry, ToolResult

if TYPE_CHECKING:
    from orchcli.audit import AuditLog


class EventKind(str, Enum):
    THINKING = "thinking"
    ASSISTANT = "assistant"
    ASSISTANT_CHUNK = "assistant_chunk"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    ERROR = "error"
    FINISHED = "finished"


@dataclass
class AgentEvent:
    kind: EventKind
    text: str = ""
    tool_name: Optional[str] = None
    tool_args: dict[str, Any] = field(default_factory=dict)
    result: Optional[ToolResult] = None


EventHandler = Callable[[AgentEvent], None]


@dataclass
class AgentResult:
    content: str
    iterations: int
    stopped_reason: str  # "completed" | "max_iterations"


class Agent:
    """Coordinates a provider and a tool registry over a conversation."""

    def __init__(
        self,
        provider: Provider,
        registry: ToolRegistry,
        *,
        system_prompt: str,
        conversation: Optional[Conversation] = None,
        max_iterations: int = 25,
        on_event: Optional[EventHandler] = None,
        approver: Optional[ApprovalCallback] = None,
        auto_approve: bool = False,
        stream: bool = False,
        audit: Optional["AuditLog"] = None,
    ) -> None:
        self.provider = provider
        self.registry = registry
        self.max_iterations = max_iterations
        self._on_event = on_event
        self._approver = approver
        self._auto_approve = auto_approve
        self._stream = stream
        self._audit = audit
        self.conversation = conversation or Conversation()
        self.conversation.set_system(system_prompt)

    # -- events ------------------------------------------------------------- #
    def _emit(self, event: AgentEvent) -> None:
        if self._on_event:
            self._on_event(event)

    # -- main loop ---------------------------------------------------------- #
    def run(self, user_input: str) -> AgentResult:
        """Process one user request, running tools until the model is done."""
        self.conversation.add(user_message(user_input))
        tool_schemas = self.registry.schemas()
        final_text = ""

        for iteration in range(1, self.max_iterations + 1):
            self._emit(AgentEvent(EventKind.THINKING, text=f"iteration {iteration}"))
            if self._stream:
                response = self.provider.chat_stream(
                    self.conversation.messages,
                    tools=tool_schemas,
                    on_text=lambda piece: self._emit(
                        AgentEvent(EventKind.ASSISTANT_CHUNK, text=piece)
                    ),
                )
            else:
                response = self.provider.chat(self.conversation.messages, tools=tool_schemas)
            self.conversation.add(assistant_message(response))

            if response.content:
                final_text = response.content
                if not self._stream:
                    self._emit(AgentEvent(EventKind.ASSISTANT, text=response.content))

            if not response.has_tool_calls:
                self._emit(AgentEvent(EventKind.FINISHED, text=final_text))
                return AgentResult(final_text, iteration, "completed")

            for call in response.tool_calls:
                self._emit(
                    AgentEvent(
                        EventKind.TOOL_CALL,
                        tool_name=call.name,
                        tool_args=call.arguments,
                    )
                )
                result = self._dispatch_tool(call.name, call.arguments)
                self._emit(
                    AgentEvent(
                        EventKind.TOOL_RESULT,
                        tool_name=call.name,
                        result=result,
                    )
                )
                self.conversation.add(
                    tool_message(call.id, call.name, result.as_message())
                )

        self._emit(
            AgentEvent(EventKind.FINISHED, text=final_text or "(stopped: iteration limit reached)")
        )
        return AgentResult(final_text, self.max_iterations, "max_iterations")

    def _dispatch_tool(self, name: str, args: dict[str, Any]) -> ToolResult:
        tool = self.registry.get(name)
        if tool is None:
            return ToolResult.failure(f"Unknown tool '{name}'.")
        if tool.mutating and not self._auto_approve and self._approver is not None:
            if not self._approver(tool, args):
                if self._audit is not None:
                    self._audit.record("tool_declined", tool=name, args=args)
                return ToolResult.failure("Action declined by user.")
        result = tool.execute(args)
        if self._audit is not None:
            self._audit.record(
                "tool_executed",
                tool=name,
                args=args,
                ok=result.ok,
                error=result.error,
            )
        return result
