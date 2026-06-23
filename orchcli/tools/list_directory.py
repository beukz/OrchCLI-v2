"""Tool: list the contents of a directory."""

from __future__ import annotations

from pathlib import Path

from orchcli.tools.base import Tool, ToolParameter, ToolResult

_IGNORE = {
    ".git", "__pycache__", "node_modules", ".venv", "venv", ".mypy_cache",
    ".pytest_cache", ".ruff_cache", "dist", "build", ".idea", ".vscode",
}


class ListDirectoryTool(Tool):
    name = "list_directory"
    description = "List files and subdirectories of a directory (optionally recursive)."
    mutating = False

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter("path", "string", "Directory to list.", required=False, default="."),
            ToolParameter(
                "recursive", "boolean", "Recurse into subdirectories.", required=False, default=False
            ),
            ToolParameter(
                "max_depth", "integer", "Maximum recursion depth.", required=False, default=3
            ),
        ]

    def run(self, path: str = ".", recursive: bool = False, max_depth: int = 3) -> ToolResult:
        root = Path(path).expanduser()
        if not root.exists():
            return ToolResult.failure(f"Directory not found: {path}")
        if not root.is_dir():
            return ToolResult.failure(f"Not a directory: {path}")

        entries: list[str] = []
        count = 0

        def walk(directory: Path, depth: int) -> None:
            nonlocal count
            try:
                children = sorted(
                    directory.iterdir(), key=lambda p: (p.is_file(), p.name.lower())
                )
            except OSError:
                return
            for child in children:
                if child.name in _IGNORE:
                    continue
                rel = child.relative_to(root)
                indent = "  " * depth
                marker = "/" if child.is_dir() else ""
                entries.append(f"{indent}{rel.name}{marker}")
                count += 1
                if recursive and child.is_dir() and depth + 1 < max_depth:
                    walk(child, depth + 1)

        walk(root, 0)
        header = f"{root} ({count} entries)"
        body = "\n".join(entries) if entries else "(empty)"
        return ToolResult.success(f"{header}\n{body}", path=str(root), count=count)
