"""Multi-agent orchestration (Phase 4).

A small "team" of specialized agents collaborate on a task:

- **Planner**   breaks the task into ordered steps.
- **Coder**     implements each step using the full toolset.
- **Reviewer**  inspects the resulting changes (read-only).
- **Security**  scans for secrets/vulnerabilities (read-only + static scan).
- **Documentation** updates docs when asked.

The orchestrator is intentionally simple and deterministic: plan, then execute
each step with the coder, then review. Each specialist is a normal
:class:`~orchcli.agent.orchestrator.Agent` with a role-specific system prompt
and an appropriate tool registry.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from orchcli.agent.memory import Conversation
from orchcli.agent.orchestrator import Agent, AgentResult
from orchcli.agent.planner import Plan, Planner
from orchcli.audit import AuditLog
from orchcli.prompts import load_prompt
from orchcli.providers.base import Provider
from orchcli.tools import build_default_registry, build_readonly_registry
from orchcli.tools.base import ApprovalCallback

# role -> (prompt filename, registry kind)
ROLE_PROMPTS: dict[str, str] = {
    "planner": "planner.md",
    "coder": "coder.md",
    "reviewer": "reviewer.md",
    "security": "security_agent.md",
    "documentation": "documentation.md",
}
READONLY_ROLES = {"reviewer", "security"}


@dataclass
class StepOutcome:
    title: str
    result: str


@dataclass
class TeamResult:
    plan: Plan
    step_outcomes: list[StepOutcome] = field(default_factory=list)
    review: str = ""

    def to_text(self) -> str:
        lines = ["# Plan", self.plan.to_text(), "", "# Execution"]
        for outcome in self.step_outcomes:
            lines.append(f"- {outcome.title}: {outcome.result[:200]}")
        if self.review:
            lines += ["", "# Review", self.review]
        return "\n".join(lines)


ProgressCallback = Callable[[str, str], None]  # (phase, message)


class Team:
    """Coordinates the specialist agents over a single task."""

    def __init__(
        self,
        provider: Provider,
        *,
        cwd: Optional[str] = None,
        approver: Optional[ApprovalCallback] = None,
        auto_approve: bool = False,
        max_iterations: int = 25,
        audit: Optional[AuditLog] = None,
        on_progress: Optional[ProgressCallback] = None,
    ) -> None:
        self.provider = provider
        self.cwd = cwd
        self.approver = approver
        self.auto_approve = auto_approve
        self.max_iterations = max_iterations
        self.audit = audit
        self._on_progress = on_progress

    def _progress(self, phase: str, message: str) -> None:
        if self._on_progress:
            self._on_progress(phase, message)

    def _build_agent(self, role: str) -> Agent:
        if role in READONLY_ROLES:
            registry = build_readonly_registry(cwd=self.cwd)
        else:
            registry = build_default_registry(auto_approve=True, cwd=self.cwd)
        return Agent(
            self.provider,
            registry,
            system_prompt=load_prompt(ROLE_PROMPTS[role]),
            conversation=Conversation(title=f"{role} agent"),
            max_iterations=self.max_iterations,
            approver=self.approver,
            auto_approve=self.auto_approve,
            audit=self.audit,
        )

    def run(self, task: str, *, context: str = "", execute: bool = True, review: bool = True) -> TeamResult:
        # 1. Plan
        self._progress("planner", "Creating a plan...")
        plan = Planner(self.provider).plan(task, context=context)
        if self.audit:
            self.audit.record("plan_created", task=task, steps=len(plan.steps))
        result = TeamResult(plan=plan)
        if not plan.steps or not execute:
            return result

        # 2. Execute each step with the coder
        coder = self._build_agent("coder")
        for index, step in enumerate(plan.steps, start=1):
            self._progress("coder", f"Step {index}/{len(plan.steps)}: {step.title}")
            instruction = (
                f"Overall task: {task}\n\n"
                f"Implement this step (step {index} of {len(plan.steps)}):\n"
                f"{step.to_text()}\n\n"
                "Use tools to make the change. Keep edits minimal and focused."
            )
            outcome: AgentResult = coder.run(instruction)
            result.step_outcomes.append(StepOutcome(title=step.title, result=outcome.content))

        # 3. Review
        if review:
            self._progress("reviewer", "Reviewing the changes...")
            reviewer = self._build_agent("reviewer")
            review_result = reviewer.run(
                f"Review the changes made for this task: {task}\n"
                "Use git_diff to inspect the work. Report correctness, quality, "
                "security, and any follow-ups."
            )
            result.review = review_result.content
        return result
