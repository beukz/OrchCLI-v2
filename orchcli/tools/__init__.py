"""Built-in tools available to the agent."""

from __future__ import annotations

from typing import Optional

from orchcli.tools.base import (
    ApprovalCallback,
    Tool,
    ToolParameter,
    ToolRegistry,
    ToolResult,
)
from orchcli.tools.edit_file import EditFileTool
from orchcli.tools.list_directory import ListDirectoryTool
from orchcli.tools.read_file import ReadFileTool
from orchcli.tools.run_command import RunCommandTool
from orchcli.tools.search_files import SearchFilesTool
from orchcli.tools.write_file import WriteFileTool

__all__ = [
    "Tool",
    "ToolParameter",
    "ToolRegistry",
    "ToolResult",
    "ApprovalCallback",
    "ReadFileTool",
    "WriteFileTool",
    "EditFileTool",
    "ListDirectoryTool",
    "SearchFilesTool",
    "RunCommandTool",
    "build_default_registry",
    "build_readonly_registry",
]


def build_default_registry(
    *,
    approver: Optional[ApprovalCallback] = None,
    auto_approve: bool = False,
    cwd: Optional[str] = None,
    include_git: bool = True,
) -> ToolRegistry:
    """Construct a registry with all built-in tools wired up."""
    registry = ToolRegistry()
    registry.register(ReadFileTool())
    registry.register(WriteFileTool())
    registry.register(EditFileTool())
    registry.register(ListDirectoryTool())
    registry.register(SearchFilesTool())
    registry.register(RunCommandTool(approver=approver, auto_approve=auto_approve, cwd=cwd))
    if include_git:
        from orchcli.tools.git_tools import register_git_tools

        register_git_tools(registry, cwd=cwd)
    return registry


def build_readonly_registry(*, cwd: Optional[str] = None) -> ToolRegistry:
    """A registry with only non-mutating tools (for review/analysis agents)."""
    registry = ToolRegistry()
    registry.register(ReadFileTool())
    registry.register(ListDirectoryTool())
    registry.register(SearchFilesTool())
    from orchcli.tools.git_tools import GitDiffTool, GitLogTool, GitStatusTool

    registry.register(GitStatusTool(cwd))
    registry.register(GitDiffTool(cwd))
    registry.register(GitLogTool(cwd))
    return registry
