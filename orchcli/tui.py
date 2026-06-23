"""Interactive terminal widgets (dependency-free).

Provides arrow-key menu selection and a slash-aware input line using raw
terminal mode on POSIX (termios/tty) and Windows (msvcrt). Everything degrades
gracefully to numbered prompts / ``input()`` when stdin/stdout is not a TTY, so
the same code paths work in pipes, CI, and tests.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from typing import Callable, Optional, Sequence, Union

# Normalized key tokens
UP = "up"
DOWN = "down"
LEFT = "left"
RIGHT = "right"
ENTER = "enter"
ESC = "esc"
CTRL_C = "ctrl_c"
BACKSPACE = "backspace"
TAB = "tab"

Key = Union[str, tuple]  # either a token above or ("char", "<c>")

# ANSI helpers
_RESET = "\033[0m"
_DIM = "\033[2m"
_BOLD = "\033[1m"
_CYAN = "\033[36m"
_INVERT = "\033[7m"
_CLEAR_LINE = "\033[2K"
_CURSOR_UP = "\033[F"
_HIDE_CURSOR = "\033[?25l"
_SHOW_CURSOR = "\033[?25h"


def interactive() -> bool:
    """True when we can drive an interactive TTY UI."""
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except (ValueError, OSError):
        return False


# --------------------------------------------------------------------------- #
# Key reading
# --------------------------------------------------------------------------- #
def read_key() -> Key:
    """Read a single normalized keypress from the terminal."""
    if os.name == "nt":  # pragma: no cover - Windows path
        return _read_key_windows()
    return _read_key_posix()


def _read_key_posix() -> Key:  # pragma: no cover - requires a real TTY
    import select
    import termios
    import tty

    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = os.read(fd, 1).decode(errors="ignore")
        if ch == "\x1b":
            ready, _, _ = select.select([fd], [], [], 0.05)
            if ready:
                seq = os.read(fd, 2).decode(errors="ignore")
                return {"[A": UP, "[B": DOWN, "[C": RIGHT, "[D": LEFT}.get(seq, ESC)
            return ESC
        if ch in ("\r", "\n"):
            return ENTER
        if ch == "\x03":
            return CTRL_C
        if ch in ("\x7f", "\b"):
            return BACKSPACE
        if ch == "\t":
            return TAB
        return ("char", ch)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def _read_key_windows() -> Key:  # pragma: no cover - Windows path
    import msvcrt

    ch = msvcrt.getwch()
    if ch in ("\r", "\n"):
        return ENTER
    if ch == "\x03":
        return CTRL_C
    if ch == "\x08":
        return BACKSPACE
    if ch == "\t":
        return TAB
    if ch in ("\x00", "\xe0"):
        ch2 = msvcrt.getwch()
        return {"H": UP, "P": DOWN, "K": LEFT, "M": RIGHT}.get(ch2, ESC)
    return ("char", ch)


def move_index(index: int, key: Key, count: int) -> int:
    """Pure helper: compute the next menu index for a navigation key."""
    if count <= 0:
        return 0
    if key == UP:
        return (index - 1) % count
    if key == DOWN:
        return (index + 1) % count
    return index


# --------------------------------------------------------------------------- #
# Menu selection
# --------------------------------------------------------------------------- #
@dataclass
class MenuItem:
    label: str
    value: object = None
    hint: str = ""

    def __post_init__(self) -> None:
        if self.value is None:
            self.value = self.label


def _coerce_items(options: Sequence[Union[str, MenuItem]]) -> list[MenuItem]:
    items: list[MenuItem] = []
    for opt in options:
        items.append(opt if isinstance(opt, MenuItem) else MenuItem(label=str(opt), value=opt))
    return items


def select(
    options: Sequence[Union[str, MenuItem]],
    *,
    title: str = "",
    default_index: int = 0,
    color: Optional[bool] = None,
) -> Optional[object]:
    """Show a single-choice menu and return the chosen value (or None if cancelled)."""
    items = _coerce_items(options)
    if not items:
        return None
    if color is None:
        color = sys.stdout.isatty()

    if not interactive():
        return _select_fallback(items, title=title, default_index=default_index)

    index = max(0, min(default_index, len(items) - 1))
    if title:
        sys.stdout.write((_BOLD + title + _RESET if color else title) + "\n")
    sys.stdout.write(_HIDE_CURSOR if color else "")
    _render_menu(items, index, color, first=True)
    try:
        while True:
            key = read_key()
            if key in (ENTER,):
                return items[index].value
            if key in (ESC, CTRL_C):
                return None
            new_index = move_index(index, key, len(items))
            if new_index != index:
                index = new_index
                _render_menu(items, index, color, first=False)
    finally:
        if color:
            sys.stdout.write(_SHOW_CURSOR)
            sys.stdout.flush()


def _render_menu(items: list[MenuItem], index: int, color: bool, *, first: bool) -> None:
    if not first:
        # Move cursor back up over the previously rendered rows.
        sys.stdout.write(_CURSOR_UP * len(items))
    for i, item in enumerate(items):
        selected = i == index
        pointer = ">" if selected else " "
        hint = f"  {_DIM}{item.hint}{_RESET}" if (item.hint and color) else (
            f"  ({item.hint})" if item.hint else ""
        )
        line = f"{pointer} {item.label}{hint}"
        if color and selected:
            line = f"{_CYAN}{_BOLD}> {item.label}{_RESET}{hint}"
        sys.stdout.write((_CLEAR_LINE if color else "") + line + "\n")
    sys.stdout.flush()


def _select_fallback(items: list[MenuItem], *, title: str, default_index: int) -> Optional[object]:
    if title:
        print(title)
    for i, item in enumerate(items, start=1):
        suffix = f" ({item.hint})" if item.hint else ""
        marker = " *" if (i - 1) == default_index else "  "
        print(f"{marker}{i}. {item.label}{suffix}")
    try:
        raw = input(f"Select [1-{len(items)}] (default {default_index + 1}): ").strip()
    except (EOFError, KeyboardInterrupt):
        return None
    if not raw:
        return items[default_index].value
    if raw.isdigit() and 1 <= int(raw) <= len(items):
        return items[int(raw) - 1].value
    # Allow typing the label directly.
    for item in items:
        if item.label == raw:
            return item.value
    return None


# --------------------------------------------------------------------------- #
# Slash-aware text input
# --------------------------------------------------------------------------- #
def text_prompt(
    prompt: str = "> ",
    *,
    slash_handler: Optional[Callable[[], Optional[str]]] = None,
    color: Optional[bool] = None,
) -> Optional[str]:
    """Read a line. If the first character typed is '/', invoke ``slash_handler``.

    The handler may show its own menu and return a command string (used as the
    line) or None to resume normal editing. Returns None on EOF/Ctrl-C.
    """
    if color is None:
        color = sys.stdout.isatty()
    styled_prompt = (_CYAN + prompt + _RESET) if color else prompt

    if not interactive():
        try:
            line = input(styled_prompt)
        except (EOFError, KeyboardInterrupt):
            return None
        if slash_handler and line.strip() == "/":
            return slash_handler()
        return line

    buffer: list[str] = []
    sys.stdout.write(styled_prompt)
    sys.stdout.flush()
    while True:
        key = read_key()
        if key == ENTER:
            sys.stdout.write("\n")
            sys.stdout.flush()
            return "".join(buffer)
        if key == CTRL_C:
            sys.stdout.write("\n")
            return None
        if key == ESC:
            continue
        if key == BACKSPACE:
            if buffer:
                buffer.pop()
                sys.stdout.write("\b \b")
                sys.stdout.flush()
            continue
        if isinstance(key, tuple) and key[0] == "char":
            ch = key[1]
            if ch == "/" and not buffer and slash_handler is not None:
                sys.stdout.write("\n")
                sys.stdout.flush()
                result = slash_handler()
                if result is None:
                    # Resume editing on a fresh prompt line.
                    sys.stdout.write(styled_prompt)
                    sys.stdout.flush()
                    continue
                return result
            buffer.append(ch)
            sys.stdout.write(ch)
            sys.stdout.flush()
