"""Tool: read the contents of a file."""

from __future__ import annotations

from pathlib import Path

from orchcli.tools.base import Tool, ToolParameter, ToolResult

_MAX_BYTES = 200_000


class ReadFileTool(Tool):
    name = "read_file"
    description = "Read a UTF-8 text file and return its contents. Optionally limit to a line range."
    mutating = False

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter("path", "string", "Path to the file to read."),
            ToolParameter("start_line", "integer", "1-based first line to read.", required=False),
            ToolParameter("end_line", "integer", "1-based last line to read (inclusive).", required=False),
        ]

    def run(self, path: str, start_line: int | None = None, end_line: int | None = None) -> ToolResult:
        file_path = Path(path).expanduser()
        if not file_path.exists():
            return ToolResult.failure(f"File not found: {path}")
        if file_path.is_dir():
            return ToolResult.failure(f"Path is a directory, not a file: {path}")
        try:
            raw = file_path.read_bytes()
        except OSError as exc:
            return ToolResult.failure(f"Could not read {path}: {exc}")
        if len(raw) > _MAX_BYTES:
            raw = raw[:_MAX_BYTES]
            truncated = True
        else:
            truncated = False
        text = raw.decode("utf-8", errors="replace")

        lines = text.splitlines()
        total = len(lines)
        if start_line is not None or end_line is not None:
            start = max((start_line or 1) - 1, 0)
            end = end_line if end_line is not None else total
            selected = lines[start:end]
            numbered = "\n".join(f"{start + i + 1:>6}\t{line}" for i, line in enumerate(selected))
            body = numbered
        else:
            body = "\n".join(f"{i + 1:>6}\t{line}" for i, line in enumerate(lines))

        note = "\n[... truncated: file exceeds size limit ...]" if truncated else ""
        return ToolResult.success(body + note, path=str(file_path), lines=total, truncated=truncated)
