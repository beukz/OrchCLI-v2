"""Implementations of the ORCHCLI subcommands."""

from __future__ import annotations

import json
from typing import Any, Optional

from orchcli import __version__
from orchcli.agent import Agent, AgentEvent, Conversation, EventKind, list_conversations
from orchcli.config.settings import (
    PROVIDER_CATALOG,
    ConfigError,
    Settings,
    config_path,
    load_settings,
    save_settings,
    supported_providers,
)
from orchcli.context import scan_project
from orchcli.prompts import load_system_prompt
from orchcli.security import RiskLevel, assess_command
from orchcli.tools import build_default_registry
from orchcli.tools.base import Tool
from orchcli.ui import UI, rich_available


# --------------------------------------------------------------------------- #
# version
# --------------------------------------------------------------------------- #
def cmd_version(ui: UI) -> int:
    ui.print(f"orchcli {__version__}")
    extras = []
    extras.append(f"rich: {'yes' if rich_available() else 'no'}")
    from orchcli.providers import litellm_available

    extras.append(f"litellm: {'yes' if litellm_available() else 'no'}")
    ui.dim("  " + " | ".join(extras))
    return 0


# --------------------------------------------------------------------------- #
# analyze
# --------------------------------------------------------------------------- #
def cmd_analyze(ui: UI, path: str = ".") -> int:
    ui.info(f"Analyzing project at {path} ...")
    report = scan_project(path)
    ui.panel(report.to_text(), title="Project Analysis")
    return 0


# --------------------------------------------------------------------------- #
# provider
# --------------------------------------------------------------------------- #
def cmd_provider(ui: UI, action: Optional[str], name: Optional[str]) -> int:
    settings = load_settings()
    if action in (None, "list"):
        rows = []
        for key, spec in PROVIDER_CATALOG.items():
            active = "*" if key == settings.provider else ""
            key_status = "not required"
            if spec.api_key_env:
                key_status = spec.api_key_env
            rows.append([active, key, spec.default_model, key_status])
        ui.table(["", "provider", "default model", "api key env"], rows, title="Providers")
        ui.dim("\nUse:  orch provider use <name>")
        return 0

    if action == "current":
        ui.print(f"Active provider: {settings.provider}")
        ui.print(f"Model          : {settings.active_model()} ({settings.qualified_model()})")
        ui.print(f"Credentials    : {'present' if settings.has_credentials() else 'MISSING'}")
        return 0

    if action == "use":
        if not name:
            ui.error("Usage: orch provider use <name>")
            return 2
        if name not in PROVIDER_CATALOG:
            ui.error(f"Unknown provider '{name}'. Supported: {', '.join(supported_providers())}")
            return 2
        settings.provider = name
        settings.model = None  # reset model override to provider default
        save_settings(settings)
        ui.success(f"Provider set to '{name}'. Default model: {settings.active_model()}")
        if not settings.has_credentials():
            spec = settings.provider_spec()
            ui.warn(f"No credentials detected. Set {spec.api_key_env} to use this provider.")
        return 0

    ui.error(f"Unknown provider action '{action}'. Use: list | use <name> | current")
    return 2


# --------------------------------------------------------------------------- #
# config
# --------------------------------------------------------------------------- #
_SETTABLE = {
    "provider", "model", "temperature", "max_tokens", "max_iterations",
    "auto_approve", "theme", "stream", "audit", "plugins",
}


def cmd_config(ui: UI, action: Optional[str], key: Optional[str], value: Optional[str]) -> int:
    settings = load_settings()
    if action in (None, "show"):
        ui.panel(json.dumps(settings.to_dict(), indent=2), title=f"Config ({config_path()})")
        return 0

    if action == "path":
        ui.print(str(config_path()))
        return 0

    if action == "set":
        if not key or value is None:
            ui.error("Usage: orch config set <key> <value>")
            return 2
        if key not in _SETTABLE:
            ui.error(f"Unknown key '{key}'. Settable: {', '.join(sorted(_SETTABLE))}")
            return 2
        try:
            _apply_setting(settings, key, value)
        except (ValueError, ConfigError) as exc:
            ui.error(str(exc))
            return 2
        save_settings(settings)
        ui.success(f"Set {key} = {getattr(settings, key)}")
        return 0

    ui.error(f"Unknown config action '{action}'. Use: show | set <key> <value> | path")
    return 2


def _apply_setting(settings: Settings, key: str, value: str) -> None:
    if key == "temperature":
        settings.temperature = float(value)
    elif key == "max_tokens":
        settings.max_tokens = None if value.lower() in {"none", "null", ""} else int(value)
    elif key == "max_iterations":
        settings.max_iterations = int(value)
    elif key == "auto_approve":
        settings.auto_approve = value.lower() in {"1", "true", "yes", "on"}
    elif key in {"stream", "audit", "plugins"}:
        setattr(settings, key, value.lower() in {"1", "true", "yes", "on"})
    elif key == "provider":
        if value not in PROVIDER_CATALOG:
            raise ValueError(f"Unknown provider '{value}'")
        settings.provider = value
    else:  # model, theme
        setattr(settings, key, value or None)


# --------------------------------------------------------------------------- #
# agent-backed commands (chat / run / resume)
# --------------------------------------------------------------------------- #
def _make_approver(ui: UI):
    def approver(tool: Tool, args: dict[str, Any]) -> bool:
        if tool.name == "run_command":
            command = args.get("command", "")
            assessment = assess_command(command)
            ui.warn("\nProposed command:")
            ui.print(f"  $ {command}")
            if assessment.level is not RiskLevel.SAFE:
                ui.dim(f"  risk: {assessment.level.value} ({assessment.reason})")
            return ui.confirm("Run this command?", default=False)
        if tool.name == "write_file":
            path = args.get("path", "")
            content = args.get("content", "")
            ui.warn(f"\nProposed write to {path} ({len(content)} bytes):")
            preview = "\n".join(content.splitlines()[:20])
            ui.code(preview, language="text")
            return ui.confirm("Apply this change?", default=False)
        if tool.name == "edit_file":
            path = args.get("path", "")
            ui.warn(f"\nProposed edit to {path}:")
            ui.diff(args.get("old_str", ""), args.get("new_str", ""), path=path)
            return ui.confirm("Apply this edit?", default=False)
        if tool.name == "git_commit":
            ui.warn("\nProposed commit:")
            ui.print(f"  message: {args.get('message', '')}")
            ui.print(f"  paths  : {args.get('paths', '.')}")
            return ui.confirm("Create this commit?", default=False)
        ui.warn(f"\nProposed action: {tool.name} {args}")
        return ui.confirm("Proceed?", default=False)

    return approver


def _print_event(ui: UI) -> Any:
    def handler(event: AgentEvent) -> None:
        if event.kind is EventKind.TOOL_CALL:
            args_preview = ", ".join(f"{k}={_short(v)}" for k, v in event.tool_args.items())
            ui.dim(f"  -> {event.tool_name}({args_preview})")
        elif event.kind is EventKind.TOOL_RESULT and event.result is not None:
            status = "ok" if event.result.ok else "failed"
            ui.dim(f"     [{status}]")
            diff = (event.result.metadata or {}).get("diff")
            if diff:
                ui.print("")
                ui.diff_text(diff)
        elif event.kind is EventKind.ASSISTANT_CHUNK and event.text:
            ui.stream_write(event.text)
        elif event.kind is EventKind.ASSISTANT and event.text:
            ui.print("\n" + event.text)
        elif event.kind is EventKind.FINISHED:
            ui.stream_flush()

    return handler


def _short(value: Any, limit: int = 60) -> str:
    text = str(value).replace("\n", " ")
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _load_plugins(ui: UI, settings: Settings, registry) -> None:
    if not settings.plugins:
        return
    try:
        from orchcli.plugins import register_plugins

        added = register_plugins(registry)
        if added:
            ui.dim(f"Loaded plugin tools: {', '.join(added)}")
    except Exception as exc:  # noqa: BLE001 - plugins are best-effort
        ui.warn(f"Plugin load warning: {exc}")


def _build_agent(ui: UI, settings: Settings, conversation: Conversation, *, system_prompt: str | None = None):
    from orchcli.audit import AuditLog
    from orchcli.providers import build_provider

    provider = build_provider(settings)
    registry = build_default_registry(auto_approve=True)  # approval handled by the agent
    _load_plugins(ui, settings, registry)
    return Agent(
        provider,
        registry,
        system_prompt=system_prompt or load_system_prompt(),
        conversation=conversation,
        max_iterations=settings.max_iterations,
        on_event=_print_event(ui),
        approver=_make_approver(ui),
        auto_approve=settings.auto_approve,
        stream=settings.stream,
        audit=AuditLog(enabled=settings.audit),
    )


def _run_turn(ui: UI, agent: Agent, message: str) -> None:
    from orchcli.providers import ProviderError

    try:
        result = agent.run(message)
    except ProviderError as exc:
        ui.error(str(exc))
        return
    if result.stopped_reason == "max_iterations":
        ui.warn("\n(stopped: reached the iteration limit)")
    agent.conversation.save()


def _seed_project_context(conversation: Conversation, path: str = ".") -> None:
    try:
        report = scan_project(path)
        conversation.project_path = report.root
        conversation.add(
            {"role": "user", "content": f"[project context]\n{report.to_context_summary()}"}
        )
    except Exception:  # noqa: BLE001 - context seeding is best-effort
        pass


def _preflight_provider(ui: UI, settings: Settings) -> bool:
    from orchcli.providers import litellm_available

    if not litellm_available():
        ui.error(
            "LLM support is not installed. Install it with:\n"
            "  pip install 'orchcli[llm]'\n"
            "Provider-free commands like 'orch analyze', 'orch provider', and "
            "'orch config' still work."
        )
        return False
    if not settings.has_credentials():
        spec = settings.provider_spec()
        ui.error(
            f"No credentials for provider '{settings.provider}'. "
            f"Set {spec.api_key_env}, or switch providers with 'orch provider use <name>'."
        )
        return False
    return True


def cmd_chat(ui: UI, message: Optional[str], no_context: bool = False) -> int:
    settings = load_settings()
    if not _preflight_provider(ui, settings):
        return 1

    conversation = Conversation()
    if not no_context:
        _seed_project_context(conversation)
    agent = _build_agent(ui, settings, conversation)

    ui.panel(
        f"ORCHCLI interactive chat\nProvider: {settings.provider} | Model: {settings.active_model()}\n"
        "Type your request. Commands: /exit, /quit.",
        title="orch",
    )

    if message:
        ui.print(f"> {message}")
        _run_turn(ui, agent, message)

    while True:
        user_input = ui.prompt("\n> ")
        if user_input is None or user_input.strip() in {"/exit", "/quit"}:
            ui.dim("Goodbye.")
            break
        if not user_input.strip():
            continue
        _run_turn(ui, agent, user_input)
    return 0


def cmd_run(ui: UI, task: str, no_context: bool = False) -> int:
    settings = load_settings()
    if not _preflight_provider(ui, settings):
        return 1
    conversation = Conversation()
    if not no_context:
        _seed_project_context(conversation)
    agent = _build_agent(ui, settings, conversation)
    ui.info(f"Task: {task}\n")
    _run_turn(ui, agent, task)
    return 0


def cmd_resume(ui: UI, conversation_id: Optional[str]) -> int:
    settings = load_settings()
    convos = list_conversations()
    if not convos:
        ui.warn("No saved conversations to resume.")
        return 0

    if conversation_id is None:
        rows = [
            [c.id, c.title, _short(c.project_path or "-", 30), str(c.user_turns())]
            for c in convos[:20]
        ]
        ui.table(["id", "title", "project", "turns"], rows, title="Saved conversations")
        ui.dim("\nResume with:  orch resume <id>   (or 'orch resume last')")
        return 0

    target = convos[0] if conversation_id == "last" else next(
        (c for c in convos if c.id == conversation_id), None
    )
    if target is None:
        ui.error(f"No conversation with id '{conversation_id}'.")
        return 2

    if not _preflight_provider(ui, settings):
        return 1
    agent = _build_agent(ui, settings, target)
    ui.panel(f"Resuming '{target.title}' ({target.id})", title="orch resume")
    while True:
        user_input = ui.prompt("\n> ")
        if user_input is None or user_input.strip() in {"/exit", "/quit"}:
            ui.dim("Goodbye.")
            break
        if not user_input.strip():
            continue
        _run_turn(ui, agent, user_input)
    return 0



# --------------------------------------------------------------------------- #
# fix (autonomous fix workflow - Phase 2)
# --------------------------------------------------------------------------- #
def cmd_fix(ui: UI, description: str, no_context: bool = False) -> int:
    from orchcli.prompts import load_prompt

    settings = load_settings()
    if not _preflight_provider(ui, settings):
        return 1
    conversation = Conversation(title=f"fix: {description[:40]}")
    if not no_context:
        _seed_project_context(conversation)
    agent = _build_agent(ui, settings, conversation, system_prompt=load_prompt("fix.md"))
    ui.panel(f"Autonomous fix\nTask: {description}", title="orch fix")
    _run_turn(ui, agent, description)
    return 0


# --------------------------------------------------------------------------- #
# plan (multi-agent system - Phase 4)
# --------------------------------------------------------------------------- #
def cmd_plan(ui: UI, task: str, execute: bool = False, no_review: bool = False) -> int:
    from orchcli.audit import AuditLog
    from orchcli.agent import Team
    from orchcli.context import scan_project
    from orchcli.providers import ProviderError, build_provider

    settings = load_settings()
    if not _preflight_provider(ui, settings):
        return 1
    try:
        provider = build_provider(settings)
    except ProviderError as exc:
        ui.error(str(exc))
        return 1

    context = ""
    try:
        context = scan_project(".").to_context_summary()
    except Exception:  # noqa: BLE001
        pass

    def on_progress(phase: str, message: str) -> None:
        ui.info(f"[{phase}] {message}")

    team = Team(
        provider,
        approver=_make_approver(ui),
        auto_approve=settings.auto_approve,
        max_iterations=settings.max_iterations,
        audit=AuditLog(enabled=settings.audit),
        on_progress=on_progress,
    )
    try:
        result = team.run(task, context=context, execute=execute, review=not no_review)
    except ProviderError as exc:
        ui.error(str(exc))
        return 1

    ui.panel(result.plan.to_text(), title="Plan")
    if execute:
        for outcome in result.step_outcomes:
            ui.rule(outcome.title)
            ui.print(outcome.result)
        if result.review:
            ui.panel(result.review, title="Review")
    else:
        ui.dim("\nRun with --execute to have the team carry out the plan.")
    return 0


# --------------------------------------------------------------------------- #
# git (Phase 3)
# --------------------------------------------------------------------------- #
def cmd_git(ui: UI, action: Optional[str], message: Optional[str]) -> int:
    from orchcli import gitutils

    if not gitutils.git_available():
        ui.error("git is not installed or not on PATH.")
        return 1
    if not gitutils.is_repo("."):
        ui.error("Not inside a git repository.")
        return 1

    action = action or "status"
    try:
        if action == "status":
            ui.panel(gitutils.status(".").to_text(), title="git status")
            return 0
        if action == "diff":
            ui.diff_text(gitutils.diff(".") or "(no unstaged changes)")
            return 0
        if action == "log":
            ui.panel(gitutils.log(".") or "(no commits)", title="git log")
            return 0
        if action == "commit":
            return _git_commit(ui, message)
    except gitutils.GitError as exc:
        ui.error(str(exc))
        return 1

    ui.error(f"Unknown git action '{action}'. Use: status | diff | log | commit")
    return 2


def _git_commit(ui: UI, message: Optional[str]) -> int:
    from orchcli import gitutils

    status = gitutils.status(".")
    if not status.staged_files:
        ui.warn("No staged changes. Stage files first (e.g. 'git add ...').")
        return 1

    if not message:
        message = _generate_commit_message(ui)
        if message is None:
            return 1
        ui.info("Proposed commit message:")
        ui.panel(message, title="commit message")
        if not ui.confirm("Commit with this message?", default=True):
            ui.dim("Aborted.")
            return 0
    out = gitutils.commit(message, ".")
    ui.success(out.strip() or "Commit created.")
    return 0


def _generate_commit_message(ui: UI) -> Optional[str]:
    from orchcli import gitutils
    from orchcli.prompts import load_prompt
    from orchcli.providers import ProviderError, build_provider, system_message, user_message

    settings = load_settings()
    if not _preflight_provider(ui, settings):
        return None
    diff = gitutils.diff(".", staged=True)
    if not diff.strip():
        ui.warn("No staged diff to summarize.")
        return None
    if len(diff) > 12000:
        diff = diff[:12000] + "\n...[truncated]"
    try:
        provider = build_provider(settings)
        response = provider.chat(
            [system_message(load_prompt("commit.md")), user_message(f"Diff:\n{diff}")]
        )
    except ProviderError as exc:
        ui.error(str(exc))
        return None
    return response.content.strip().strip("`")


# --------------------------------------------------------------------------- #
# review (Phase 3)
# --------------------------------------------------------------------------- #
def cmd_review(ui: UI, target: Optional[str]) -> int:
    from orchcli import gitutils, secrets_scan
    from orchcli.prompts import load_prompt
    from orchcli.providers import ProviderError, build_provider, system_message, user_message

    if not gitutils.git_available() or not gitutils.is_repo("."):
        ui.error("Not inside a git repository.")
        return 1

    staged = target == "staged"
    try:
        diff = gitutils.diff(".", staged=staged)
    except gitutils.GitError as exc:
        ui.error(str(exc))
        return 1
    if not diff.strip():
        ui.warn("No changes to review." + ("" if staged else " (try 'orch review staged')"))
        return 0

    # Static secret scan over the changed content (always runs, no LLM needed).
    findings = secrets_scan.scan_text(diff, path="<diff>")
    if findings:
        ui.warn("Potential secrets detected in the diff:")
        for f in findings:
            ui.print(f"  - {f.kind}: {f.excerpt}")
        ui.print("")

    settings = load_settings()
    if not _preflight_provider(ui, settings):
        ui.dim("(LLM review skipped; static scan above still applies.)")
        return 0
    review_diff = diff if len(diff) <= 16000 else diff[:16000] + "\n...[truncated]"
    try:
        provider = build_provider(settings)
        response = provider.chat(
            [system_message(load_prompt("review.md")), user_message(f"Diff to review:\n{review_diff}")]
        )
    except ProviderError as exc:
        ui.error(str(exc))
        return 1
    ui.panel(response.content, title="Code Review")
    return 0


# --------------------------------------------------------------------------- #
# audit (Phase 4 / security)
# --------------------------------------------------------------------------- #
def cmd_audit(ui: UI, action: Optional[str], limit: int = 20) -> int:
    from orchcli.audit import AuditLog

    log = AuditLog()
    if action == "clear":
        log.clear()
        ui.success("Audit log cleared.")
        return 0
    entries = log.read(limit=limit)
    if not entries:
        ui.dim("Audit log is empty.")
        return 0
    rows = []
    for entry in entries:
        detail = entry.get("tool") or entry.get("task") or ""
        status = "ok" if entry.get("ok", True) else "FAIL"
        rows.append([entry.get("ts", ""), entry.get("action", ""), str(detail), status])
    ui.table(["time", "action", "detail", "status"], rows, title=f"Audit log ({log.path})")
    return 0


# --------------------------------------------------------------------------- #
# plugins (Phase 4)
# --------------------------------------------------------------------------- #
def cmd_plugins(ui: UI, action: Optional[str]) -> int:
    from orchcli.plugins import PluginError, load_plugins, plugins_dir

    if action == "path":
        ui.print(str(plugins_dir()))
        return 0
    try:
        tools = load_plugins()
    except PluginError as exc:
        ui.error(str(exc))
        return 1
    if not tools:
        ui.dim(f"No plugins found in {plugins_dir()}.")
        ui.dim("Add a .py file there that uses @orchcli.plugins.tool to define custom tools.")
        return 0
    rows = [[t.name, "mutating" if t.mutating else "read-only", t.description[:60]] for t in tools]
    ui.table(["tool", "kind", "description"], rows, title=f"Plugins ({plugins_dir()})")
    return 0
