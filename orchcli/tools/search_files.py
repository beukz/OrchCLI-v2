"""Tool: search file contents for a regex pattern."""

from __future__ import annotations

import re
from pathlib import Path

from orchcli.tools.base import Tool, ToolParameter, ToolResult

_IGNORE_DIRS = {
    ".git", "__pycache__", "node_modules", ".venv", "venv", ".mypy_cache",
    ".pytest_cache", ".ruff_cache", "dist", "build",
}
_MAX_MATCHES = 200


class SearchFilesTool(Tool):
    name = "search_files"
    description = (
        "Search for a regular-expression pattern across files in a directory tree "
        "and return matching lines with their file and line number."
    )
    mutating = False

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter("pattern", "string", "Regular expression to search for."),
            ToolParameter("path", "string", "Root directory to search.", required=False, default="."),
            ToolParameter(
                "glob", "string", "Filename glob filter, e.g. '*.py'.", required=False, default="*"
            ),
            ToolParameter(
                "case_sensitive", "boolean", "Case-sensitive matching.", required=False, default=False
            ),
        ]

    def run(
        self,
        pattern: str,
        path: str = ".",
        glob: str = "*",
        case_sensitive: bool = False,
    ) -> ToolResult:
        root = Path(path).expanduser()
        if not root.exists():
            return ToolResult.failure(f"Path not found: {path}")
        try:
            flags = 0 if case_sensitive else re.IGNORECASE
            regex = re.compile(pattern, flags)
        except re.error as exc:
            return ToolResult.failure(f"Invalid regex: {exc}")

        matches: list[str] = []
        files_scanned = 0
        truncated = False

        candidates = root.rglob(glob) if root.is_dir() else [root]
        for file_path in candidates:
            if not file_path.is_file():
                continue
            if any(part in _IGNORE_DIRS for part in file_path.parts):
                continue
            files_scanned += 1
            try:
                with file_path.open("r", encoding="utf-8", errors="ignore") as handle:
                    for lineno, line in enumerate(handle, start=1):
                        if regex.search(line):
                            rel = file_path.relative_to(root) if root.is_dir() else file_path
                            matches.append(f"{rel}:{lineno}: {line.rstrip()}")
                            if len(matches) >= _MAX_MATCHES:
                                truncated = True
                                break
            except OSError:
                continue
            if truncated:
                break

        if not matches:
            return ToolResult.success(
                f"No matches for '{pattern}' in {files_scanned} files.", count=0
            )
        note = "\n[... truncated: too many matches ...]" if truncated else ""
        return ToolResult.success(
            "\n".join(matches) + note, count=len(matches), files_scanned=files_scanned
        )
