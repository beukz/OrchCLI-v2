"""Git tools exposed to the agent.

Read-only git operations (status, diff, log) are safe; committing and staging
are mutating and therefore gated by the approval flow.
"""

from __future__ import annotations

from typing import Optional

from orchcli import gitutils
from orchcli.tools.base import Tool, ToolParameter, ToolRegistry, ToolResult


class GitStatusTool(Tool):
    name = "git_status"
    description = "Show the working-tree status of the git repository (branch, staged, unstaged, untracked)."
    mutating = False

    def __init__(self, cwd: Optional[str] = None) -> None:
        self._cwd = cwd

    @property
    def parameters(self) -> list[ToolParameter]:
        return []

    def run(self) -> ToolResult:
        try:
            return ToolResult.success(gitutils.status(self._cwd).to_text())
        except gitutils.GitError as exc:
            return ToolResult.failure(str(exc))


class GitDiffTool(Tool):
    name = "git_diff"
    description = "Show the git diff. Set staged=true for staged changes (git diff --cached)."
    mutating = False

    def __init__(self, cwd: Optional[str] = None) -> None:
        self._cwd = cwd

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter("staged", "boolean", "Show staged changes.", required=False, default=False),
        ]

    def run(self, staged: bool = False) -> ToolResult:
        try:
            out = gitutils.diff(self._cwd, staged=staged)
            return ToolResult.success(out or "(no changes)")
        except gitutils.GitError as exc:
            return ToolResult.failure(str(exc))


class GitLogTool(Tool):
    name = "git_log"
    description = "Show recent commit history (oneline)."
    mutating = False

    def __init__(self, cwd: Optional[str] = None) -> None:
        self._cwd = cwd

    @property
    def parameters(self) -> list[ToolParameter]:
        return [ToolParameter("limit", "integer", "Number of commits.", required=False, default=10)]

    def run(self, limit: int = 10) -> ToolResult:
        try:
            return ToolResult.success(gitutils.log(self._cwd, limit=limit) or "(no commits)")
        except gitutils.GitError as exc:
            return ToolResult.failure(str(exc))


class GitCommitTool(Tool):
    name = "git_commit"
    description = (
        "Stage the given paths (or all changes) and create a commit with the "
        "provided message. This is a mutating action requiring approval."
    )
    mutating = True

    def __init__(self, cwd: Optional[str] = None) -> None:
        self._cwd = cwd

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter("message", "string", "Commit message."),
            ToolParameter(
                "paths",
                "string",
                "Space-separated paths to stage. Use '.' for everything.",
                required=False,
                default=".",
            ),
        ]

    def run(self, message: str, paths: str = ".") -> ToolResult:
        try:
            path_list = paths.split() if paths else ["."]
            gitutils.add(path_list, self._cwd)
            out = gitutils.commit(message, self._cwd)
            return ToolResult.success(out.strip() or "Commit created.")
        except gitutils.GitError as exc:
            return ToolResult.failure(str(exc))


def register_git_tools(registry: ToolRegistry, cwd: Optional[str] = None) -> None:
    """Register all git tools into ``registry`` (skips silently if git missing)."""
    registry.register(GitStatusTool(cwd))
    registry.register(GitDiffTool(cwd))
    registry.register(GitLogTool(cwd))
    registry.register(GitCommitTool(cwd))
