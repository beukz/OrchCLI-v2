"""Static secret scanning.

A dependency-free regex scanner that flags likely hard-coded secrets (API keys,
private keys, tokens). Used by the Security agent and ``orch review`` to catch
credentials before they are committed. Heuristic by design: it favors catching
obvious secrets and may produce false positives.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from orchcli.context.project_scanner import _iter_files

# (label, compiled pattern)
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("AWS access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("AWS secret access key", re.compile(r"(?i)aws.{0,20}?(secret|key).{0,5}['\"][0-9a-zA-Z/+]{40}['\"]")),
    ("Private key block", re.compile(r"-----BEGIN (RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[0-9A-Za-z]{36,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("OpenAI API key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("Generic bearer token", re.compile(r"(?i)bearer\s+[a-z0-9._\-]{20,}")),
    ("Generic secret assignment", re.compile(
        r"(?i)(password|passwd|secret|api[_-]?key|token)\s*[:=]\s*['\"][^'\"]{8,}['\"]"
    )),
]

_SKIP_SUFFIXES = {".lock", ".min.js", ".map", ".png", ".jpg", ".gif", ".pdf", ".zip"}


@dataclass
class Finding:
    path: str
    line: int
    kind: str
    excerpt: str

    def to_text(self) -> str:
        return f"{self.path}:{self.line}: [{self.kind}] {self.excerpt}"


def scan_text(text: str, *, path: str = "<text>") -> list[Finding]:
    findings: list[Finding] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for label, pattern in _PATTERNS:
            if pattern.search(line):
                excerpt = line.strip()
                if len(excerpt) > 100:
                    excerpt = excerpt[:97] + "..."
                findings.append(Finding(path=path, line=lineno, kind=label, excerpt=excerpt))
                break  # one finding per line is enough
    return findings


def scan_path(root: str | Path = ".", *, max_files: int = 2000) -> list[Finding]:
    """Scan a file or directory tree for likely secrets."""
    root_path = Path(root).expanduser()
    findings: list[Finding] = []
    files: Iterable[Path]
    if root_path.is_file():
        files = [root_path]
    else:
        files = _iter_files(root_path)

    count = 0
    for file_path in files:
        if file_path.suffix.lower() in _SKIP_SUFFIXES:
            continue
        if count >= max_files:
            break
        count += 1
        try:
            text = file_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel = file_path.name if root_path.is_file() else str(file_path)
        findings.extend(scan_text(text, path=rel))
    return findings
