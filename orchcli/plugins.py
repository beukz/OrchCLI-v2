"""Plugin system.

Users can drop Python files into ``~/.orchcli/plugins`` (or any directory) that
define custom tools with the :func:`tool` decorator. ORCHCLI imports them at
startup and registers the resulting tools with the agent.

Example plugin (``~/.orchcli/plugins/hello.py``)::

    from orchcli.plugins import tool

    @tool(description="Say hello to NAME.")
    def greet(name: str) -> str:
        return f"Hello, {name}!"
"""

from __future__ import annotations

import importlib.util
import inspect
from pathlib import Path
from typing import Any, Callable, Optional

from orchcli.config.settings import config_dir
from orchcli.tools.base import Tool, ToolParameter, ToolRegistry, ToolResult

# Tools registered by the most recent decorator pass.
_REGISTERED: list[Tool] = []

_PY_TO_JSON = {
    str: "string",
    int: "integer",
    float: "number",
    bool: "boolean",
    list: "array",
    dict: "object",
}


def plugins_dir() -> Path:
    return config_dir() / "plugins"


class FunctionTool(Tool):
    """A Tool backed by a plain Python function."""

    def __init__(
        self,
        func: Callable[..., Any],
        *,
        name: str,
        description: str,
        parameters: list[ToolParameter],
        mutating: bool,
    ) -> None:
        self._func = func
        self.name = name
        self.description = description
        self.mutating = mutating
        self._parameters = parameters

    @property
    def parameters(self) -> list[ToolParameter]:
        return self._parameters

    def run(self, **kwargs: Any) -> ToolResult:
        result = self._func(**kwargs)
        if isinstance(result, ToolResult):
            return result
        return ToolResult.success("" if result is None else str(result))


def tool(
    _func: Optional[Callable[..., Any]] = None,
    *,
    name: Optional[str] = None,
    description: Optional[str] = None,
    mutating: bool = False,
    parameters: Optional[list[ToolParameter]] = None,
):
    """Decorator that turns a function into a registered ORCHCLI tool."""

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        params = parameters if parameters is not None else _infer_parameters(func)
        ftool = FunctionTool(
            func,
            name=name or func.__name__,
            description=description or (inspect.getdoc(func) or "").strip() or func.__name__,
            parameters=params,
            mutating=mutating,
        )
        _REGISTERED.append(ftool)
        return func

    if _func is not None:  # used as @tool without parentheses
        return decorator(_func)
    return decorator


def _infer_parameters(func: Callable[..., Any]) -> list[ToolParameter]:
    signature = inspect.signature(func)
    params: list[ToolParameter] = []
    for name, param in signature.parameters.items():
        if param.kind in (param.VAR_POSITIONAL, param.VAR_KEYWORD):
            continue
        json_type = _PY_TO_JSON.get(param.annotation, "string")
        required = param.default is inspect.Parameter.empty
        params.append(
            ToolParameter(
                name=name,
                type=json_type,
                description=f"Parameter '{name}'.",
                required=required,
                default=None if required else param.default,
            )
        )
    return params


def load_plugins(directory: Optional[Path] = None) -> list[Tool]:
    """Import every ``*.py`` file in ``directory`` and return the tools they define."""
    directory = directory or plugins_dir()
    if not directory.exists():
        return []
    _REGISTERED.clear()
    loaded: list[Tool] = []
    for path in sorted(directory.glob("*.py")):
        if path.name.startswith("_"):
            continue
        before = len(_REGISTERED)
        try:
            _import_file(path)
        except Exception as exc:  # noqa: BLE001 - a bad plugin must not crash the CLI
            raise PluginError(f"Failed to load plugin {path.name}: {exc}") from exc
        loaded.extend(_REGISTERED[before:])
    return loaded


def register_plugins(registry: ToolRegistry, directory: Optional[Path] = None) -> list[str]:
    """Load plugins and register them, returning the names that were added."""
    added: list[str] = []
    for plugin_tool in load_plugins(directory):
        if plugin_tool.name in registry:
            continue
        registry.register(plugin_tool)
        added.append(plugin_tool.name)
    return added


def _import_file(path: Path) -> None:
    spec = importlib.util.spec_from_file_location(f"orchcli_plugin_{path.stem}", path)
    if spec is None or spec.loader is None:
        raise PluginError(f"Could not load module spec for {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)


class PluginError(Exception):
    """Raised when a plugin cannot be loaded."""
