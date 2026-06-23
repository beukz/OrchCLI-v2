"""Tests for the interactive ChatSession slash-command handling."""

import pytest

from orchcli.agent.memory import Conversation
from orchcli.cli import commands
from orchcli.config.settings import Settings
from orchcli.providers.base import AssistantResponse, Provider
from orchcli.ui import UI


class FakeProvider(Provider):
    name = "fake"

    def chat(self, messages, tools=None):
        return AssistantResponse(content="ok")


@pytest.fixture
def session(monkeypatch, tmp_path):
    monkeypatch.setenv("ORCHCLI_HOME", str(tmp_path))
    # Avoid needing LiteLLM: the session builds its provider through this factory.
    monkeypatch.setattr("orchcli.providers.build_provider", lambda settings: FakeProvider())
    ui = UI(use_rich=False, color=False)
    settings = Settings(provider="openai")
    convo = Conversation()
    convo.set_system("sys")
    convo.add({"role": "user", "content": "hi"})
    return commands.ChatSession(ui, settings, convo, auto=False)


def test_exit_command_stops_loop(session):
    assert session._handle_slash("/exit") is False
    assert session._handle_slash("/quit") is False


def test_help_and_info_keep_alive(session):
    assert session._handle_slash("/help") is True
    assert session._handle_slash("/info") is True


def test_auto_toggle(session):
    assert session.auto is False
    assert session._handle_slash("/auto") is True
    assert session.auto is True
    session._handle_slash("/auto")
    assert session.auto is False


def test_clear_keeps_only_system(session):
    assert any(m["role"] != "system" for m in session.conversation.messages)
    session._handle_slash("/clear")
    assert all(m["role"] == "system" for m in session.conversation.messages)


def test_model_command_uses_selection(session, monkeypatch):
    # Simulate the user picking a specific model from the menu.
    monkeypatch.setattr("orchcli.tui.select", lambda *a, **k: "gpt-4o-mini")
    monkeypatch.setattr("builtins.input", lambda *a, **k: "")
    session._handle_slash("/model")
    assert session.settings.model == "gpt-4o-mini"


def test_unknown_command_keeps_alive(session):
    assert session._handle_slash("/bogus") is True
