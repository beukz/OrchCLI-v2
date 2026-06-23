"""Tool framework: the contract every agent tool implements.

Tools are the only way the agent affects the environment. Each tool exposes a
JSON-schema description (compatible with OpenAI/Anthropic/LiteLLM function
calling) and a synchronous ``run`` method. Tools may declare themselves
``mutating`` so the orchestrator knows to request human approval.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Any, Callable, Optional


@dataclass
class ToolResult:
    """Outcome of a tool invocation."""

    ok: bool
    output: str
    error: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def success(cls, output: str, **metadata: Any) -> "ToolResult":
        return cls(ok=True, output=output, metadata=metadata)

    @classmethod
    def failure(cls, error: str, **metadata: Any) -> "ToolResult":
        return cls(ok=False, output="", error=error, metadata=metadata)

    def as_message(self) -> str:
        """Render the result as text to feed back to the model."""
        if self.ok:
            return self.output
        return f"ERROR: {self.error}"


@dataclass
class ToolParameter:
    name: str
    type: str  # JSON schema type: string, integer, boolean, ...
    description: str
    required: bool = True
    enum: Optional[list[str]] = None
    default: Any = None


class Tool(abc.ABC):
    """Base class for all tools."""

    #: Unique tool name exposed to the model.
    name: str = ""
    #: One-line description shown to the model.
    description: str = ""
    #: Whether running this tool changes state (and may need approval).
    mutating: bool = False

    @property
    @abc.abstractmethod
    def parameters(self) -> list[ToolParameter]:
        """Declared parameters for this tool."""

    @abc.abstractmethod
    def run(self, **kwargs: Any) -> ToolResult:
        """Execute the tool with validated arguments."""

    # -- function-calling schema ------------------------------------------- #
    def to_schema(self) -> dict[str, Any]:
        """Return an OpenAI/LiteLLM-style function tool schema."""
        properties: dict[str, Any] = {}
        required: list[str] = []
        for param in self.parameters:
            prop: dict[str, Any] = {"type": param.type, "description": param.description}
            if param.enum:
                prop["enum"] = param.enum
            properties[param.name] = prop
            if param.required:
                required.append(param.name)
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }

    # -- argument validation ----------------------------------------------- #
    def validate_args(self, args: dict[str, Any]) -> dict[str, Any]:
        """Fill defaults and ensure required args are present."""
        validated: dict[str, Any] = {}
        for param in self.parameters:
            if param.name in args and args[param.name] is not None:
                validated[param.name] = args[param.name]
            elif not param.required:
                validated[param.name] = param.default
            else:
                raise ValueError(f"Missing required argument '{param.name}' for tool '{self.name}'")
        return validated

    def execute(self, args: dict[str, Any]) -> ToolResult:
        """Validate then run, converting exceptions into failures."""
        try:
            validated = self.validate_args(args)
        except ValueError as exc:
            return ToolResult.failure(str(exc))
        try:
            return self.run(**validated)
        except Exception as exc:  # noqa: BLE001 - surface any tool error to the model
            return ToolResult.failure(f"{type(exc).__name__}: {exc}")


class ToolRegistry:
    """Holds the set of tools available to an agent."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> Tool:
        if not tool.name:
            raise ValueError("Tool must define a non-empty name")
        if tool.name in self._tools:
            raise ValueError(f"Tool '{tool.name}' is already registered")
        self._tools[tool.name] = tool
        return tool

    def get(self, name: str) -> Optional[Tool]:
        return self._tools.get(name)

    def __contains__(self, name: object) -> bool:
        return name in self._tools

    def __len__(self) -> int:
        return len(self._tools)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def all(self) -> list[Tool]:
        return list(self._tools.values())

    def schemas(self) -> list[dict[str, Any]]:
        return [tool.to_schema() for tool in self._tools.values()]


# An optional approval callback: given a tool and its args, return True to allow.
ApprovalCallback = Callable[[Tool, dict[str, Any]], bool]
