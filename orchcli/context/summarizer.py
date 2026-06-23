"""Heuristic, dependency-free file summaries.

Produces a one-line summary per source file by extracting its module docstring
or leading comment, plus the names of top-level definitions. This feeds "smart
context loading" so the agent can see a map of the project without loading
every file in full.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from orchcli.context.project_scanner import _iter_files  # reuse the ignore-aware walker

_MAX_DEFS = 8


def summarize_file(path: str | Path) -> str:
    """Return a short, human-readable summary of a single file."""
    file_path = Path(path)
    suffix = file_path.suffix.lower()
    try:
        text = file_path.read_text(encoding="utf-8", errors="ignore")
    except OSError as exc:
        return f"(unreadable: {exc})"

    if suffix == ".py":
        return _summarize_python(text)
    return _summarize_generic(text)


def _summarize_python(text: str) -> str:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return _summarize_generic(text)

    doc = ast.get_docstring(tree)
    defs: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            defs.append(f"{node.name}()")
        elif isinstance(node, ast.ClassDef):
            defs.append(f"class {node.name}")
    summary_parts = []
    if doc:
        summary_parts.append(doc.strip().splitlines()[0])
    if defs:
        shown = ", ".join(defs[:_MAX_DEFS])
        more = "" if len(defs) <= _MAX_DEFS else f", +{len(defs) - _MAX_DEFS} more"
        summary_parts.append(f"defines {shown}{more}")
    return " | ".join(summary_parts) if summary_parts else "(no top-level definitions)"


def _summarize_generic(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        cleaned = re.sub(r"^[#/*\-\s]+", "", stripped)
        if cleaned:
            return cleaned[:120]
    return "(empty file)"


def summarize_project(root: str | Path = ".", *, max_files: int = 200) -> dict[str, str]:
    """Return a mapping of relative file path -> one-line summary."""
    root_path = Path(root).expanduser().resolve()
    summaries: dict[str, str] = {}
    count = 0
    for file_path in _iter_files(root_path):
        if file_path.suffix.lower() not in {".py", ".js", ".ts", ".go", ".rs", ".java", ".rb"}:
            continue
        if count >= max_files:
            break
        rel = str(file_path.relative_to(root_path))
        summaries[rel] = summarize_file(file_path)
        count += 1
    return summaries


def summaries_to_text(summaries: dict[str, str]) -> str:
    return "\n".join(f"- {path}: {summary}" for path, summary in sorted(summaries.items()))
