"""Tool: execute a shell command.

The tool itself enforces the security policy: blocked commands are refused
outright, and an optional ``approver`` callback gates anything mutating so the
human stays in the loop.
"""

from __future__ import annotations

import subprocess
from typing import Optional

from orchcli.security import RiskLevel, assess_command
from orchcli.tools.base import ApprovalCallback, Tool, ToolParameter, ToolResult

_DEFAULT_TIMEOUT = 120


class RunCommandTool(Tool):
    name = "run_command"
    description = (
        "Execute a shell command in the working directory and return its stdout, "
        "stderr, and exit code. Destructive commands are blocked; mutating commands "
        "require user approval."
    )
    mutating = True

    def __init__(
        self,
        approver: Optional[ApprovalCallback] = None,
        auto_approve: bool = False,
        cwd: Optional[str] = None,
    ) -> None:
        self._approver = approver
        self._auto_approve = auto_approve
        self._cwd = cwd

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter("command", "string", "The shell command to run."),
            ToolParameter(
                "timeout", "integer", "Timeout in seconds.", required=False, default=_DEFAULT_TIMEOUT
            ),
        ]

    def run(self, command: str, timeout: int = _DEFAULT_TIMEOUT) -> ToolResult:
        assessment = assess_command(command)
        if assessment.level is RiskLevel.BLOCKED:
            return ToolResult.failure(
                f"Refused: command blocked by safety policy ({assessment.reason}).",
                risk="blocked",
                reason=assessment.reason,
            )

        if assessment.needs_confirmation and not self._auto_approve:
            approved = self._approver(self, {"command": command}) if self._approver else False
            if not approved:
                return ToolResult.failure(
                    "Command not approved by user.", risk=assessment.level.value
                )

        try:
            completed = subprocess.run(
                command,
                shell=True,
                cwd=self._cwd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return ToolResult.failure(f"Command timed out after {timeout}s.")
        except OSError as exc:
            return ToolResult.failure(f"Failed to execute command: {exc}")

        parts = [f"$ {command}", f"exit code: {completed.returncode}"]
        if completed.stdout:
            parts.append("--- stdout ---\n" + completed.stdout.rstrip())
        if completed.stderr:
            parts.append("--- stderr ---\n" + completed.stderr.rstrip())
        output = "\n".join(parts)
        return ToolResult(
            ok=completed.returncode == 0,
            output=output,
            error=None if completed.returncode == 0 else f"non-zero exit ({completed.returncode})",
            metadata={"exit_code": completed.returncode},
        )
