"""Project context: scanning, summaries, smart loading."""

from orchcli.context.project_scanner import ProjectReport, scan_project
from orchcli.context.summarizer import summarize_file, summarize_project, summaries_to_text
from orchcli.context.tokenizer import (
    estimate_messages_tokens,
    estimate_tokens,
    fit_to_budget,
)

__all__ = [
    "ProjectReport",
    "scan_project",
    "summarize_file",
    "summarize_project",
    "summaries_to_text",
    "estimate_tokens",
    "estimate_messages_tokens",
    "fit_to_budget",
]
