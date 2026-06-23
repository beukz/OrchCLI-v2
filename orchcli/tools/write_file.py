"""Tool: create or overwrite a file."""

from __future__ import annotations

from pathlib import Path

from orchcli.tools.base import Tool, ToolParameter, ToolResult


class WriteFileTool(Tool):
    name = "write_file"
    description = (
        "Create a new file or overwrite an existing one with the given content. "
        "This is a mutating action and is subject to user approval."
    )
    mutating = True

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter("path", "string", "Path of the file to write."),
            ToolParameter("content", "string", "Full UTF-8 content to write to the file."),
            ToolParameter(
                "create_dirs",
                "boolean",
                "Create parent directories if they do not exist.",
                required=False,
                default=True,
            ),
        ]

    def run(self, path: str, content: str, create_dirs: bool = True) -> ToolResult:
        file_path = Path(path).expanduser()
        existed = file_path.exists()
        try:
            if create_dirs:
                file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(content, encoding="utf-8")
        except OSError as exc:
            return ToolResult.failure(f"Could not write {path}: {exc}")
        verb = "Overwrote" if existed else "Created"
        line_count = content.count("\n") + (1 if content and not content.endswith("\n") else 0)
        return ToolResult.success(
            f"{verb} {file_path} ({line_count} lines, {len(content)} bytes).",
            path=str(file_path),
            existed=existed,
            bytes=len(content),
        )
