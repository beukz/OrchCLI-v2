"""Conversation memory and persistence.

A :class:`Conversation` is an ordered list of chat messages plus lightweight
metadata. Conversations are persisted as JSON under
``~/.orchcli/conversations`` so ``orch resume`` can pick up where you left off.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from orchcli.config.settings import config_dir


def conversations_dir() -> Path:
    return config_dir() / "conversations"


@dataclass
class Conversation:
    """An ordered transcript of messages with metadata."""

    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    title: str = "Untitled session"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    project_path: Optional[str] = None
    messages: list[dict[str, Any]] = field(default_factory=list)

    # -- mutation ----------------------------------------------------------- #
    def add(self, message: dict[str, Any]) -> None:
        self.messages.append(message)
        self.updated_at = time.time()

    def extend(self, messages: list[dict[str, Any]]) -> None:
        self.messages.extend(messages)
        self.updated_at = time.time()

    def set_system(self, content: str) -> None:
        """Ensure a single system message sits at the front of the transcript."""
        non_system = [m for m in self.messages if m.get("role") != "system"]
        self.messages = [{"role": "system", "content": content}, *non_system]

    def user_turns(self) -> int:
        return sum(1 for m in self.messages if m.get("role") == "user")

    def maybe_title_from_first_user(self) -> None:
        if self.title != "Untitled session":
            return
        for m in self.messages:
            if m.get("role") == "user" and m.get("content"):
                text = str(m["content"]).strip().splitlines()[0]
                self.title = (text[:57] + "...") if len(text) > 60 else text
                return

    # -- serialization ------------------------------------------------------ #
    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "project_path": self.project_path,
            "messages": self.messages,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Conversation":
        return cls(
            id=data.get("id", uuid.uuid4().hex[:12]),
            title=data.get("title", "Untitled session"),
            created_at=data.get("created_at", time.time()),
            updated_at=data.get("updated_at", time.time()),
            project_path=data.get("project_path"),
            messages=data.get("messages", []),
        )

    # -- persistence -------------------------------------------------------- #
    def save(self, directory: Optional[Path] = None) -> Path:
        directory = directory or conversations_dir()
        directory.mkdir(parents=True, exist_ok=True)
        self.maybe_title_from_first_user()
        path = directory / f"{self.id}.json"
        path.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")
        return path

    @classmethod
    def load(cls, conversation_id: str, directory: Optional[Path] = None) -> "Conversation":
        directory = directory or conversations_dir()
        path = directory / f"{conversation_id}.json"
        if not path.exists():
            raise FileNotFoundError(f"No conversation with id '{conversation_id}'")
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))


def list_conversations(directory: Optional[Path] = None) -> list[Conversation]:
    """Return saved conversations, most recently updated first."""
    directory = directory or conversations_dir()
    if not directory.exists():
        return []
    out: list[Conversation] = []
    for path in directory.glob("*.json"):
        try:
            out.append(Conversation.from_dict(json.loads(path.read_text(encoding="utf-8"))))
        except (json.JSONDecodeError, OSError):
            continue
    out.sort(key=lambda c: c.updated_at, reverse=True)
    return out


def latest_conversation(directory: Optional[Path] = None) -> Optional[Conversation]:
    convos = list_conversations(directory)
    return convos[0] if convos else None
