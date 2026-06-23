"""Planner: turn a high-level task into an ordered list of concrete steps.

The planner asks the model for a plan and parses the response. Parsing is
robust to several formats (JSON array, numbered list, bulleted list) so it
degrades gracefully across providers, and is unit-testable without an LLM.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Optional

from orchcli.providers.base import Provider, system_message, user_message
from orchcli.prompts import load_prompt


@dataclass
class Step:
    title: str
    detail: str = ""

    def to_text(self) -> str:
        return f"{self.title}" + (f" - {self.detail}" if self.detail else "")


@dataclass
class Plan:
    task: str
    steps: list[Step] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.steps)

    def to_text(self) -> str:
        if not self.steps:
            return "(empty plan)"
        return "\n".join(f"{i}. {s.to_text()}" for i, s in enumerate(self.steps, start=1))


def parse_plan(task: str, text: str) -> Plan:
    """Parse a model response into a :class:`Plan`."""
    text = (text or "").strip()
    if not text:
        return Plan(task=task)

    # 1) Try JSON (possibly inside a code fence).
    json_text = _strip_code_fence(text)
    parsed = _try_json(json_text)
    if parsed is not None:
        return Plan(task=task, steps=parsed)

    # 2) Fall back to line parsing (numbered or bulleted).
    steps: list[Step] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        m = re.match(r"^(?:\d+[.)]|[-*•])\s+(.*)$", stripped)
        if not m:
            continue
        content = m.group(1).strip()
        title, _, detail = content.partition(" - ")
        steps.append(Step(title=title.strip(), detail=detail.strip()))
    return Plan(task=task, steps=steps)


def _strip_code_fence(text: str) -> str:
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    return fence.group(1).strip() if fence else text


def _try_json(text: str) -> Optional[list[Step]]:
    if not (text.startswith("[") or text.startswith("{")):
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if isinstance(data, dict):
        data = data.get("steps", [])
    if not isinstance(data, list):
        return None
    steps: list[Step] = []
    for item in data:
        if isinstance(item, str):
            steps.append(Step(title=item.strip()))
        elif isinstance(item, dict):
            title = str(item.get("title") or item.get("step") or item.get("name") or "").strip()
            detail = str(item.get("detail") or item.get("description") or "").strip()
            if title:
                steps.append(Step(title=title, detail=detail))
    return steps or None


class Planner:
    """LLM-backed planner."""

    def __init__(self, provider: Provider) -> None:
        self.provider = provider

    def plan(self, task: str, *, context: str = "") -> Plan:
        prompt = load_prompt("planner.md")
        content = f"Task: {task}"
        if context:
            content += f"\n\nProject context:\n{context}"
        messages = [system_message(prompt), user_message(content)]
        response = self.provider.chat(messages)
        return parse_plan(task, response.content)
