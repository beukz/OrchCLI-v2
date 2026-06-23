"""Terminal UI helpers.

Uses `rich` when it is installed for nicely formatted output, and falls back to
plain ``print`` otherwise. This keeps the core dependency-free while still
giving a polished experience when the ``[ui]`` extra is installed.
"""

from __future__ import annotations

import difflib
import sys
from typing import Iterable, Optional

try:  # pragma: no cover - depends on optional dependency
    from rich.console import Console
    from rich.panel import Panel
    from rich.syntax import Syntax
    from rich.table import Table

    _RICH = True
except Exception:  # noqa: BLE001
    _RICH = False


# ANSI fallback colors
_RESET = "\033[0m"
_COLORS = {
    "cyan": "\033[36m",
    "green": "\033[32m",
    "yellow": "\033[33m",
    "red": "\033[31m",
    "dim": "\033[2m",
    "bold": "\033[1m",
}


class UI:
    """Presentation layer with a Rich backend and a plaintext fallback."""

    def __init__(self, *, color: Optional[bool] = None, use_rich: Optional[bool] = None) -> None:
        self.rich_enabled = _RICH if use_rich is None else (use_rich and _RICH)
        self._console = Console() if self.rich_enabled else None
        if color is None:
            color = sys.stdout.isatty()
        self.color = color

    # -- low level ---------------------------------------------------------- #
    def _c(self, text: str, color: str) -> str:
        if not self.color:
            return text
        return f"{_COLORS.get(color, '')}{text}{_RESET}"

    def print(self, message: str = "") -> None:
        if self._console:
            self._console.print(message, highlight=False)
        else:
            print(message)

    def rule(self, title: str = "") -> None:
        if self._console:
            self._console.rule(title)
        else:
            line = "-" * 60
            print(f"{line} {title}" if title else line)

    # -- semantic helpers --------------------------------------------------- #
    def info(self, message: str) -> None:
        self.print(self._plain_or_rich(message, "cyan"))

    def success(self, message: str) -> None:
        self.print(self._plain_or_rich(message, "green"))

    def warn(self, message: str) -> None:
        self.print(self._plain_or_rich(message, "yellow"))

    def error(self, message: str) -> None:
        prefix = "Error: "
        if self._console:
            self._console.print(f"[bold red]{prefix}[/bold red]{message}")
        else:
            print(self._c(prefix, "red") + message, file=sys.stderr)

    def dim(self, message: str) -> None:
        self.print(self._plain_or_rich(message, "dim"))

    def _plain_or_rich(self, message: str, color: str) -> str:
        if self._console:
            return f"[{color}]{message}[/{color}]"
        return self._c(message, color)

    # -- structured output -------------------------------------------------- #
    def panel(self, body: str, title: str = "") -> None:
        if self._console:
            self._console.print(Panel(body, title=title, expand=False))
        else:
            self.rule(title)
            print(body)
            self.rule()

    def table(self, columns: list[str], rows: Iterable[list[str]], title: str = "") -> None:
        rows = list(rows)
        if self._console:
            table = Table(title=title or None)
            for col in columns:
                table.add_column(col, overflow="fold")
            for row in rows:
                table.add_row(*[str(c) for c in row])
            self._console.print(table)
            return
        # plaintext table
        widths = [len(c) for c in columns]
        for row in rows:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(str(cell)))
        if title:
            print(title)
        header = "  ".join(c.ljust(widths[i]) for i, c in enumerate(columns))
        print(header)
        print("  ".join("-" * widths[i] for i in range(len(columns))))
        for row in rows:
            print("  ".join(str(c).ljust(widths[i]) for i, c in enumerate(row)))

    def code(self, code: str, language: str = "python") -> None:
        if self._console:
            self._console.print(Syntax(code, language, theme="monokai", line_numbers=False))
        else:
            print(code)

    def diff(self, before: str, after: str, *, path: str = "") -> None:
        """Render a unified diff between two strings."""
        diff_lines = list(
            difflib.unified_diff(
                before.splitlines(),
                after.splitlines(),
                fromfile=f"a/{path}" if path else "before",
                tofile=f"b/{path}" if path else "after",
                lineterm="",
            )
        )
        if not diff_lines:
            self.dim("(no changes)")
            return
        self._render_diff_lines(diff_lines)

    def diff_text(self, diff_str: str) -> None:
        """Render an already-computed unified diff string with coloring."""
        if not diff_str.strip():
            self.dim("(no changes)")
            return
        self._render_diff_lines(diff_str.splitlines())

    def _render_diff_lines(self, diff_lines: list[str]) -> None:
        for line in diff_lines:
            if line.startswith("+") and not line.startswith("+++"):
                self.print(self._plain_or_rich(line, "green"))
            elif line.startswith("-") and not line.startswith("---"):
                self.print(self._plain_or_rich(line, "red"))
            elif line.startswith("@@"):
                self.print(self._plain_or_rich(line, "cyan"))
            else:
                self.print(line)

    # -- streaming ---------------------------------------------------------- #
    def stream_write(self, text: str) -> None:
        """Write a streamed chunk without a trailing newline."""
        sys.stdout.write(text)
        sys.stdout.flush()

    def stream_flush(self) -> None:
        """Finish a streamed message with a newline."""
        sys.stdout.write("\n")
        sys.stdout.flush()

    # -- input -------------------------------------------------------------- #
    def confirm(self, question: str, default: bool = False) -> bool:
        """Ask a yes/no question. Returns ``default`` when input is unavailable."""
        suffix = " [Y/n] " if default else " [y/N] "
        try:
            answer = input(self._c(question, "yellow") + suffix).strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return default
        if not answer:
            return default
        return answer in {"y", "yes"}

    def prompt(self, label: str = "> ") -> Optional[str]:
        """Read a line of input, returning None on EOF/interrupt."""
        try:
            return input(self._c(label, "cyan"))
        except (EOFError, KeyboardInterrupt):
            print()
            return None


def rich_available() -> bool:
    return _RICH
