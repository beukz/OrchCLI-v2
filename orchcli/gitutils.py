"""Lightweight Git integration.

Wraps the ``git`` CLI via subprocess so there is no hard dependency on
GitPython (which remains an optional extra). All functions raise
:class:`GitError` on failure and return plain strings/structures.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Optional


class GitError(Exception):
    """Raised when a git operation fails or git is unavailable."""


@dataclass
class FileStatus:
    path: str
    index_status: str  # staged change code (e.g. 'M', 'A', ' ')
    work_status: str    # working-tree change code

    @property
    def staged(self) -> bool:
        return self.index_status not in {" ", "?"}

    @property
    def untracked(self) -> bool:
        return self.index_status == "?" and self.work_status == "?"


@dataclass
class RepoStatus:
    branch: str
    files: list[FileStatus] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not self.files

    @property
    def staged_files(self) -> list[FileStatus]:
        return [f for f in self.files if f.staged]

    def to_text(self) -> str:
        lines = [f"On branch {self.branch}"]
        if self.clean:
            lines.append("Working tree clean.")
            return "\n".join(lines)
        staged = self.staged_files
        if staged:
            lines.append("\nStaged changes:")
            lines.extend(f"  {f.index_status}  {f.path}" for f in staged)
        unstaged = [f for f in self.files if not f.staged and not f.untracked]
        if unstaged:
            lines.append("\nUnstaged changes:")
            lines.extend(f"  {f.work_status}  {f.path}" for f in unstaged)
        untracked = [f for f in self.files if f.untracked]
        if untracked:
            lines.append("\nUntracked files:")
            lines.extend(f"  ?  {f.path}" for f in untracked)
        return "\n".join(lines)


def git_available() -> bool:
    return shutil.which("git") is not None


def _run(args: list[str], cwd: Optional[str] = None, check: bool = True) -> str:
    if not git_available():
        raise GitError("git is not installed or not on PATH.")
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitError(f"git {' '.join(args)} failed: {exc}") from exc
    if check and completed.returncode != 0:
        raise GitError(completed.stderr.strip() or f"git {' '.join(args)} failed")
    return completed.stdout


def is_repo(cwd: Optional[str] = None) -> bool:
    try:
        out = _run(["rev-parse", "--is-inside-work-tree"], cwd=cwd, check=False)
        return out.strip() == "true"
    except GitError:
        return False


def current_branch(cwd: Optional[str] = None) -> str:
    out = _run(["rev-parse", "--abbrev-ref", "HEAD"], cwd=cwd, check=False).strip()
    return out or "(detached)"


def status(cwd: Optional[str] = None) -> RepoStatus:
    if not is_repo(cwd):
        raise GitError("Not a git repository.")
    raw = _run(["status", "--porcelain=v1"], cwd=cwd)
    files: list[FileStatus] = []
    for line in raw.splitlines():
        if not line:
            continue
        index_status = line[0]
        work_status = line[1] if len(line) > 1 else " "
        path = line[3:].strip()
        files.append(FileStatus(path=path, index_status=index_status, work_status=work_status))
    return RepoStatus(branch=current_branch(cwd), files=files)


def diff(cwd: Optional[str] = None, *, staged: bool = False, paths: Optional[list[str]] = None) -> str:
    args = ["diff"]
    if staged:
        args.append("--cached")
    if paths:
        args.append("--")
        args.extend(paths)
    return _run(args, cwd=cwd)


def add(paths: list[str], cwd: Optional[str] = None) -> None:
    _run(["add", *paths], cwd=cwd)


def commit(message: str, cwd: Optional[str] = None, *, allow_empty: bool = False) -> str:
    args = ["commit", "-m", message]
    if allow_empty:
        args.append("--allow-empty")
    return _run(args, cwd=cwd)


def log(cwd: Optional[str] = None, *, limit: int = 10) -> str:
    return _run(["log", f"-{limit}", "--oneline", "--decorate"], cwd=cwd)


def diff_stat(cwd: Optional[str] = None, *, staged: bool = False) -> str:
    args = ["diff", "--stat"]
    if staged:
        args.append("--cached")
    return _run(args, cwd=cwd)
