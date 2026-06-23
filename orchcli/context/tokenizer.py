"""Rough token estimation and context-budget helpers.

We avoid a hard dependency on tiktoken. A simple heuristic (~4 characters per
token) is good enough for budgeting which files/messages to include in context.
"""

from __future__ import annotations

from typing import Any

_CHARS_PER_TOKEN = 4


def estimate_tokens(text: str) -> int:
    """Estimate the number of tokens in ``text``."""
    if not text:
        return 0
    # Blend a char-based and word-based estimate for a slightly better guess.
    char_estimate = len(text) / _CHARS_PER_TOKEN
    word_estimate = len(text.split()) * 1.3
    return int(max(char_estimate, word_estimate))


def estimate_messages_tokens(messages: list[dict[str, Any]]) -> int:
    total = 0
    for message in messages:
        content = message.get("content") or ""
        if isinstance(content, str):
            total += estimate_tokens(content)
        total += 4  # per-message overhead
    return total


def fit_to_budget(messages: list[dict[str, Any]], max_tokens: int) -> list[dict[str, Any]]:
    """Trim the middle of a conversation to fit within ``max_tokens``.

    The system message (first) and the most recent messages are always kept;
    older middle messages are dropped first.
    """
    if estimate_messages_tokens(messages) <= max_tokens or len(messages) <= 2:
        return messages

    system = messages[:1] if messages and messages[0].get("role") == "system" else []
    rest = messages[len(system):]

    kept_tail: list[dict[str, Any]] = []
    running = estimate_messages_tokens(system)
    for message in reversed(rest):
        cost = estimate_messages_tokens([message])
        if running + cost > max_tokens and kept_tail:
            break
        kept_tail.insert(0, message)
        running += cost
    return [*system, *kept_tail]
