"""Command safety analysis and approval policy.

The agent never executes shell commands directly. Every proposed command is
classified here so the CLI can block obviously destructive operations and
require human confirmation for anything risky.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from enum import Enum


class RiskLevel(str, Enum):
    SAFE = "safe"          # read-only / harmless
    CAUTION = "caution"    # mutating, needs confirmation
    BLOCKED = "blocked"    # never run automatically


@dataclass
class CommandAssessment:
    command: str
    level: RiskLevel
    reason: str

    @property
    def is_blocked(self) -> bool:
        return self.level is RiskLevel.BLOCKED

    @property
    def needs_confirmation(self) -> bool:
        return self.level is not RiskLevel.SAFE


# Patterns that should NEVER run automatically. Matched against the raw command
# string (case-insensitive) so we catch variations regardless of tokenization.
_BLOCKED_PATTERNS: list[tuple[str, str]] = [
    (r"\brm\s+(-[a-z]*\s+)*(-[a-z]*r[a-z]*f|-[a-z]*f[a-z]*r)\b", "recursive force delete (rm -rf)"),
    (r":\(\)\s*\{\s*:\|\:&\s*\}\s*;", "fork bomb"),
    (r"\bmkfs(\.\w+)?\b", "filesystem format"),
    (r"\bformat\b\s+[a-z]:", "disk format"),
    (r"\bdel\b\s+/[sq]", "recursive Windows delete"),
    (r"\bshutdown\b", "system shutdown"),
    (r"\breboot\b", "system reboot"),
    (r"\bhalt\b", "system halt"),
    (r"\bpoweroff\b", "system power off"),
    (r"\bdd\b.*\bof=/dev/", "raw write to a device"),
    (r">\s*/dev/sd[a-z]", "overwrite a block device"),
    (r"\bchmod\b\s+-R\s+0?00", "strip all permissions recursively"),
    (r"\b(curl|wget)\b.+\|\s*(sudo\s+)?(sh|bash)\b", "pipe remote script to a shell"),
    (r"\bgit\b.+\bpush\b.+(--force|-f)\b", "force push"),
    (r"\bsudo\s+rm\b", "privileged delete"),
]

# Commands/tokens that mutate state -> require confirmation but are allowed.
_CAUTION_BINARIES = {
    "rm", "rmdir", "mv", "cp", "git", "pip", "pip3", "npm", "yarn", "pnpm",
    "poetry", "uv", "apt", "apt-get", "brew", "dnf", "yum", "pacman",
    "docker", "kubectl", "terraform", "make", "chmod", "chown", "kill",
    "pkill", "systemctl", "service", "sudo",
}
_CAUTION_PATTERNS: list[tuple[str, str]] = [
    (r">{1,2}", "redirects output to a file"),
    (r"\binstall\b", "installs software"),
    (r"\buninstall\b", "removes software"),
]

# Read-only binaries that are safe to run without confirmation.
_SAFE_BINARIES = {
    "ls", "cat", "pwd", "echo", "grep", "find", "head", "tail", "wc",
    "which", "whoami", "date", "env", "tree", "diff", "stat", "file",
    "python", "python3", "node", "go", "cargo", "ruff", "black", "mypy",
    "pytest", "git",  # git is re-classified below for read vs write subcommands
}

_SAFE_GIT_SUBCOMMANDS = {"status", "log", "diff", "show", "branch", "remote", "rev-parse"}


def assess_command(command: str) -> CommandAssessment:
    """Classify ``command`` into a :class:`RiskLevel`."""
    stripped = command.strip()
    if not stripped:
        return CommandAssessment(command, RiskLevel.SAFE, "empty command")

    lowered = stripped.lower()
    for pattern, reason in _BLOCKED_PATTERNS:
        if re.search(pattern, lowered):
            return CommandAssessment(stripped, RiskLevel.BLOCKED, reason)

    # Tokenize the first simple command to inspect the leading binary.
    try:
        tokens = shlex.split(stripped)
    except ValueError:
        tokens = stripped.split()

    binary = tokens[0] if tokens else ""
    binary_base = binary.rsplit("/", 1)[-1]

    # git read-only subcommands are safe; mutating ones need confirmation.
    if binary_base == "git" and len(tokens) > 1:
        if tokens[1] in _SAFE_GIT_SUBCOMMANDS:
            return CommandAssessment(stripped, RiskLevel.SAFE, "read-only git command")
        return CommandAssessment(stripped, RiskLevel.CAUTION, "git command may modify the repository")

    for pattern, reason in _CAUTION_PATTERNS:
        if re.search(pattern, lowered):
            return CommandAssessment(stripped, RiskLevel.CAUTION, reason)

    if binary_base in _CAUTION_BINARIES:
        return CommandAssessment(stripped, RiskLevel.CAUTION, f"'{binary_base}' can modify your system")

    if binary_base in _SAFE_BINARIES:
        return CommandAssessment(stripped, RiskLevel.SAFE, "read-only command")

    # Unknown binary -> be conservative and ask.
    return CommandAssessment(stripped, RiskLevel.CAUTION, "unrecognized command")


def is_safe_path(path: str) -> bool:
    """Heuristic guard against writing outside the user's intent.

    Flags absolute writes to obviously sensitive system locations. This is a
    best-effort check; the CLI still confirms destructive writes.
    """
    sensitive_prefixes = ("/etc", "/bin", "/sbin", "/usr", "/boot", "/dev", "/sys", "/proc")
    normalized = path.strip()
    return not any(normalized == p or normalized.startswith(p + "/") for p in sensitive_prefixes)
