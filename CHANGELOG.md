# Changelog

All notable changes to ORCHCLI are documented in this file. The format is based
on [Keep a Changelog](https://keepachangelog.com/), and this project adheres to
[Semantic Versioning](https://semver.org/).

## [1.1.0] - 2026-06-23

Interactive terminal experience and autonomous mode.

### Added
- **Arrow-key menus** (dependency-free): `orch provider use` now lets you pick a
  provider with Up/Down + Enter instead of printing a table.
- **Secure key entry**: after selecting a provider you're prompted for the API
  key (hidden input), stored in `~/.orchcli/credentials.json` with `0600`
  permissions and kept out of `config.json`. Environment variables still win.
- **Model selection**: pick a model from a per-provider catalog (or enter a
  custom one). Offered on `orch` startup and via the `/model` command.
- **Slash commands** in chat: press `/` to open a command menu. Commands:
  `/model`, `/provider`, `/auto`, `/context`, `/clear`, `/info`, `/help`,
  `/exit`.
- **Autonomous mode**: `--auto` (alias `--yolo`) on `chat`/`run`/`fix`/`plan`,
  and a `/auto` toggle in chat, run mutating actions without confirmation.
- Startup banner shows the active provider, model, and mode.

### Notes
- All interactive widgets fall back to numbered prompts / `input()` when stdin
  or stdout is not a TTY, so pipes, CI, and scripts keep working.

## [1.0.0] - 2026-06-23

First production release. Phases 1-4 complete.

### Added

**Phase 1 - MVP**
- Provider-agnostic LLM layer via LiteLLM (Ollama, OpenAI, Anthropic, Gemini,
  OpenRouter, DeepSeek, Mistral, Groq, Together, OpenAI-compatible).
- Tool-based agent loop with human-in-the-loop approval.
- Tools: `read_file`, `write_file`, `list_directory`, `search_files`,
  `run_command`.
- `orch chat`, `orch run`, `orch analyze`, `orch provider`, `orch config`,
  `orch resume`, `orch version`.
- Command safety policy (block / caution / safe) and project scanner.
- JSON configuration with environment-based API keys.

**Phase 2 - Coding assistant**
- `edit_file` tool with unified-diff output and approval preview.
- Token streaming with tool-call accumulation.
- Autonomous `orch fix` workflow.

**Phase 3 - Git intelligence**
- Dependency-free git integration (`gitutils`) plus agent git tools.
- `orch git status|diff|log|commit` with LLM-generated Conventional Commits
  messages.
- `orch review [diff|staged]` combining a static secret scan with an LLM review.

**Phase 4 - Advanced agent system**
- Multi-agent team (planner, coder, reviewer, security, documentation) and
  `orch plan [--execute]`.
- Plugin system (`@orchcli.plugins.tool` decorator + loader) and `orch plugins`.
- Append-only audit log and `orch audit`.
- Context management: token estimation/budgeting, heuristic file summaries,
  and a static secret scanner.

### Notes
- The core runs with zero hard dependencies; `rich`, `litellm`, and `GitPython`
  are optional extras.
