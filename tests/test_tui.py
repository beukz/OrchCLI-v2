"""Tests for the interactive TUI helpers (logic + non-TTY fallbacks)."""

import builtins

import pytest

from orchcli import tui
from orchcli.tui import MenuItem, move_index


def test_move_index_wraps():
    assert move_index(0, tui.UP, 3) == 2
    assert move_index(2, tui.DOWN, 3) == 0
    assert move_index(1, tui.DOWN, 3) == 2
    assert move_index(1, tui.UP, 3) == 0


def test_move_index_ignores_other_keys():
    assert move_index(1, tui.ENTER, 3) == 1
    assert move_index(1, ("char", "x"), 3) == 1


def test_move_index_empty():
    assert move_index(0, tui.DOWN, 0) == 0


def test_menuitem_defaults_value_to_label():
    item = MenuItem(label="openai")
    assert item.value == "openai"
    item2 = MenuItem(label="x", value="y")
    assert item2.value == "y"


def _force_non_interactive(monkeypatch):
    monkeypatch.setattr(tui, "interactive", lambda: False)


def test_select_fallback_by_number(monkeypatch):
    _force_non_interactive(monkeypatch)
    monkeypatch.setattr(builtins, "input", lambda *a, **k: "2")
    result = tui.select(["a", "b", "c"], title="pick")
    assert result == "b"


def test_select_fallback_default_on_blank(monkeypatch):
    _force_non_interactive(monkeypatch)
    monkeypatch.setattr(builtins, "input", lambda *a, **k: "")
    result = tui.select(["a", "b", "c"], default_index=2)
    assert result == "c"


def test_select_fallback_by_label(monkeypatch):
    _force_non_interactive(monkeypatch)
    monkeypatch.setattr(builtins, "input", lambda *a, **k: "anthropic")
    result = tui.select(["openai", "anthropic"], title="pick")
    assert result == "anthropic"


def test_select_fallback_eof_returns_none(monkeypatch):
    _force_non_interactive(monkeypatch)

    def _raise(*a, **k):
        raise EOFError

    monkeypatch.setattr(builtins, "input", _raise)
    assert tui.select(["a", "b"]) is None


def test_select_empty_options():
    assert tui.select([]) is None


def test_text_prompt_fallback_returns_line(monkeypatch):
    _force_non_interactive(monkeypatch)
    monkeypatch.setattr(builtins, "input", lambda *a, **k: "hello world")
    assert tui.text_prompt("> ") == "hello world"


def test_text_prompt_slash_triggers_handler(monkeypatch):
    _force_non_interactive(monkeypatch)
    monkeypatch.setattr(builtins, "input", lambda *a, **k: "/")
    assert tui.text_prompt("> ", slash_handler=lambda: "/model") == "/model"


def test_text_prompt_eof_returns_none(monkeypatch):
    _force_non_interactive(monkeypatch)

    def _raise(*a, **k):
        raise EOFError

    monkeypatch.setattr(builtins, "input", _raise)
    assert tui.text_prompt("> ") is None
