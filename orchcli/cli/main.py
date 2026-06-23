"""ORCHCLI entry point and argument parsing."""

from __future__ import annotations

import argparse
import sys
from typing import Optional

from orchcli.cli import commands
from orchcli.ui import UI


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="orch",
        description="ORCHCLI - a terminal-native, provider-agnostic AI coding assistant.",
    )
    parser.add_argument("--version", action="store_true", help="Show version and exit.")
    parser.add_argument("--no-color", action="store_true", help="Disable colored output.")
    parser.add_argument("--plain", action="store_true", help="Disable the Rich UI backend.")
    parser.add_argument(
        "--auto",
        "--yolo",
        dest="auto",
        action="store_true",
        help="Autonomous mode: run mutating actions without asking for approval.",
    )

    sub = parser.add_subparsers(dest="command", metavar="<command>")

    # chat (also the default when no subcommand is given)
    p_chat = sub.add_parser("chat", help="Start an interactive chat session.")
    p_chat.add_argument("message", nargs="?", help="Optional first message.")
    p_chat.add_argument("--no-context", action="store_true", help="Do not seed project context.")
    p_chat.add_argument("--auto", "--yolo", dest="auto", action="store_true",
                        default=argparse.SUPPRESS, help="Autonomous mode (no approval prompts).")

    # analyze
    p_analyze = sub.add_parser("analyze", help="Analyze the current project.")
    p_analyze.add_argument("path", nargs="?", default=".", help="Project path (default: .).")

    # provider
    p_provider = sub.add_parser("provider", help="Inspect or switch LLM providers.")
    p_provider.add_argument("action", nargs="?", choices=["list", "use", "current"], help="Action.")
    p_provider.add_argument("name", nargs="?", help="Provider name (for 'use').")

    # config
    p_config = sub.add_parser("config", help="Show or change configuration.")
    p_config.add_argument("action", nargs="?", choices=["show", "set", "path"], help="Action.")
    p_config.add_argument("key", nargs="?", help="Setting key (for 'set').")
    p_config.add_argument("value", nargs="?", help="Setting value (for 'set').")

    # run
    p_run = sub.add_parser("run", help="Run a single agent task and exit.")
    p_run.add_argument("task", help="The task description for the agent.")
    p_run.add_argument("--no-context", action="store_true", help="Do not seed project context.")
    p_run.add_argument("--auto", "--yolo", dest="auto", action="store_true",
                       default=argparse.SUPPRESS, help="Autonomous mode (no approval prompts).")

    # fix
    p_fix = sub.add_parser("fix", help="Autonomously diagnose and fix an issue.")
    p_fix.add_argument("description", help="Description of the bug or change.")
    p_fix.add_argument("--no-context", action="store_true", help="Do not seed project context.")
    p_fix.add_argument("--auto", "--yolo", dest="auto", action="store_true",
                       default=argparse.SUPPRESS, help="Autonomous mode (no approval prompts).")

    # plan (multi-agent)
    p_plan = sub.add_parser("plan", help="Plan a task with the agent team (optionally execute).")
    p_plan.add_argument("task", help="The task to plan.")
    p_plan.add_argument("--execute", action="store_true", help="Carry out the plan after creating it.")
    p_plan.add_argument("--no-review", action="store_true", help="Skip the review phase when executing.")
    p_plan.add_argument("--auto", "--yolo", dest="auto", action="store_true",
                        default=argparse.SUPPRESS, help="Autonomous mode (no approval prompts).")

    # git
    p_git = sub.add_parser("git", help="Git helpers (status, diff, log, commit).")
    p_git.add_argument("action", nargs="?", choices=["status", "diff", "log", "commit"], help="Action.")
    p_git.add_argument("-m", "--message", help="Commit message (for 'commit'). Omit to generate one.")

    # review
    p_review = sub.add_parser("review", help="Review uncommitted changes.")
    p_review.add_argument("target", nargs="?", choices=["diff", "staged"], help="What to review.")

    # audit
    p_audit = sub.add_parser("audit", help="Show or clear the audit log.")
    p_audit.add_argument("action", nargs="?", choices=["show", "clear"], help="Action.")
    p_audit.add_argument("--limit", type=int, default=20, help="Number of entries to show.")

    # plugins
    p_plugins = sub.add_parser("plugins", help="List installed plugin tools.")
    p_plugins.add_argument("action", nargs="?", choices=["list", "path"], help="Action.")

    # resume
    p_resume = sub.add_parser("resume", help="List or resume saved conversations.")
    p_resume.add_argument("id", nargs="?", help="Conversation id, or 'last'.")

    # version
    sub.add_parser("version", help="Show version information.")

    return parser


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    ui = UI(color=not args.no_color, use_rich=not args.plain)

    if args.version or args.command == "version":
        return commands.cmd_version(ui)

    command = args.command or "chat"
    auto = getattr(args, "auto", False)

    try:
        if command == "chat":
            return commands.cmd_chat(
                ui, getattr(args, "message", None), getattr(args, "no_context", False), auto
            )
        if command == "analyze":
            return commands.cmd_analyze(ui, args.path)
        if command == "provider":
            return commands.cmd_provider(ui, args.action, args.name)
        if command == "config":
            return commands.cmd_config(ui, args.action, args.key, args.value)
        if command == "run":
            return commands.cmd_run(ui, args.task, args.no_context, auto)
        if command == "fix":
            return commands.cmd_fix(ui, args.description, args.no_context, auto)
        if command == "plan":
            return commands.cmd_plan(ui, args.task, args.execute, args.no_review, auto)
        if command == "git":
            return commands.cmd_git(ui, args.action, args.message)
        if command == "review":
            return commands.cmd_review(ui, args.target)
        if command == "audit":
            return commands.cmd_audit(ui, args.action, args.limit)
        if command == "plugins":
            return commands.cmd_plugins(ui, args.action)
        if command == "resume":
            return commands.cmd_resume(ui, args.id, auto)
    except KeyboardInterrupt:
        ui.dim("\nInterrupted.")
        return 130
    except Exception as exc:  # noqa: BLE001 - top-level safety net
        ui.error(f"{type(exc).__name__}: {exc}")
        return 1

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
