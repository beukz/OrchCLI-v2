"""Tool: make a targeted edit to an existing file.

Unlike ``write_file`` (which replaces the whole file), this performs a precise
string replacement and returns a unified diff of the change so it can be shown
to the user for approval.
"""

from __future__ import annotations

import difflib
from pathlib import Path

from orchcli.tools.base import Tool, ToolParameter, ToolResult


def unified_diff(before: str, after: str, path: str = "") -> str:
    diff = difflib.unified_diff(
        before.splitlines(),
        after.splitlines(),
        fromfile=f"a/{path}" if path else "before",
        tofile=f"b/{path}" if path else "after",
        lineterm="",
    )
    return "\n".join(diff)


class EditFileTool(Tool):
    name = "edit_file"
    description = (
        "Replace an exact string in an existing file with new text and return a "
        "unified diff. Use this for targeted edits instead of rewriting the file. "
        "The old_str must match exactly (including whitespace) and be unique unless "
        "replace_all is true. This is a mutating action."
    )
    mutating = True

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter("path", "string", "Path of the file to edit."),
            ToolParameter("old_str", "string", "Exact text to find and replace."),
            ToolParameter("new_str", "string", "Replacement text."),
            ToolParameter(
                "replace_all",
                "boolean",
                "Replace every occurrence instead of requiring a unique match.",
                required=False,
                default=False,
            ),
        ]

    def run(self, path: str, old_str: str, new_str: str, replace_all: bool = False) -> ToolResult:
        file_path = Path(path).expanduser()
        if not file_path.exists():
            return ToolResult.failure(f"File not found: {path}")
        if file_path.is_dir():
            return ToolResult.failure(f"Path is a directory: {path}")
        try:
            original = file_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            return ToolResult.failure(f"Could not read {path}: {exc}")

        occurrences = original.count(old_str)
        if occurrences == 0:
            return ToolResult.failure(
                "old_str not found in file. It must match exactly, including whitespace."
            )
        if occurrences > 1 and not replace_all:
            return ToolResult.failure(
                f"old_str is not unique ({occurrences} matches). Add surrounding "
                f"context to make it unique, or set replace_all=true."
            )

        updated = original.replace(old_str, new_str) if replace_all else original.replace(
            old_str, new_str, 1
        )
        if updated == original:
            return ToolResult.success("No change (old_str equals new_str).", path=str(file_path))

        try:
            file_path.write_text(updated, encoding="utf-8")
        except OSError as exc:
            return ToolResult.failure(f"Could not write {path}: {exc}")

        diff = unified_diff(original, updated, path=file_path.name)
        replaced = occurrences if replace_all else 1
        return ToolResult.success(
            f"Edited {file_path} ({replaced} replacement(s)).\n{diff}",
            path=str(file_path),
            replacements=replaced,
            diff=diff,
        )
