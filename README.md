# ORCHCLI

A terminal-native, provider-agnostic AI coding assistant — inspired by tools
like Claude Code, Gemini CLI, and OpenAI Codex CLI.

ORCHCLI gives you a tool-using AI agent in your terminal that can understand a
codebase, read and modify files, run approved commands, and work across many
LLM providers.

> **Status:** Phases 1-4 complete (v1.0.0). See [Roadmap](#roadmap).

---

## Highlights

- **Provider-agnostic** — Ollama, OpenAI, Anthropic, Gemini, OpenRouter,
  DeepSeek, Mistral, Groq, Together AI, and any OpenAI-compatible endpoint
  (via [LiteLLM](https://github.com/BerriAI/litellm)).
- **Tool-based agent** — the model never touches your machine directly. It
  requests tools; ORCHCLI executes them and returns the results.
- **Human-in-the-loop** — mutating actions (file writes, shell commands) require
  confirmation; destructive commands are blocked outright.
- **Zero hard dependencies** — the core runs on the Python standard library.
  `rich` (pretty UI) and `litellm` (model access) are optional extras.

---

## Installation

Requires Python 3.10+.

```bash
# Core only (analyze, provider/config management, tools)
pip install -e .

# With LLM support (recommended — enables chat/run)
pip install -e '.[llm]'

# With pretty terminal UI
pip install -e '.[ui]'

# Everything
pip install -e '.[all]'
```

This installs the `orch` command.

---

## Quick start

```bash
# Analyze the current project (no LLM required)
orch analyze

# Pick a provider interactively (arrow keys), enter your API key, choose a model
orch provider use

# Start chatting — shows provider/model, offers a model picker, press '/' for commands
orch

# One-shot task, fully autonomous (no approval prompts)
orch run "add type hints to utils.py" --auto
```

### Interactive experience

- **`orch provider use`** opens an arrow-key menu of providers. After you choose
  one, ORCHCLI prompts for the API key (hidden input) and lets you select a
  model. Keys are saved to `~/.orchcli/credentials.json` (`0600`), never to
  `config.json`; environment variables always take precedence.
- **On `orch` startup** the banner shows the active provider/model/mode and
  offers a model picker.
- **Slash commands**: press `/` at the chat prompt to open a command menu
  (or type them directly):

  | Command | Action |
  |---|---|
  | `/model` | Choose the model for the current provider |
  | `/provider` | Switch the LLM provider (and enter a key if needed) |
  | `/auto` | Toggle autonomous mode on/off |
  | `/context` | Re-scan and reload project context |
  | `/clear` | Clear the conversation history |
  | `/info` | Show current provider, model, and mode |
  | `/help` | List commands |
  | `/exit` | Leave the session |

- **Autonomous mode**: pass `--auto` (alias `--yolo`) to `chat`, `run`, `fix`,
  or `plan` to let the agent apply edits and run (non-destructive) commands
  without per-action confirmation. Destructive commands are still blocked.

> All menus fall back to simple numbered prompts when not attached to a TTY
> (pipes, CI, scripts), so automation keeps working.

### Using a local model with Ollama (no API key)

```bash
orch provider use ollama
orch run "summarize the project structure"
```

---

## Commands

| Command | Description |
|---|---|
| `orch` / `orch chat [msg]` | Interactive chat: provider/model banner, slash commands, `--auto`. |
| `orch run "<task>"` | Run a single agent task and exit (`--auto` for no prompts). |
| `orch fix "<bug>"` | Autonomously diagnose and fix an issue (locate → diagnose → edit → verify). |
| `orch plan "<task>" [--execute]` | Multi-agent team: plan a task, optionally execute and review it. |
| `orch analyze [path]` | Summarize a project: stack, files, heuristic issues. |
| `orch git status\|diff\|log` | Read-only git helpers. |
| `orch git commit [-m msg]` | Commit staged changes; generates a Conventional Commits message if `-m` is omitted. |
| `orch review [diff\|staged]` | Static secret scan + LLM review of changes. |
| `orch provider use [name]` | Switch provider — interactive menu + key entry + model pick when no name. |
| `orch provider list\|current` | List providers / show the active one. |
| `orch config show\|set <k> <v>\|path` | View or change configuration. |
| `orch plugins list\|path` | List custom plugin tools. |
| `orch audit show\|clear` | Inspect the append-only action log. |
| `orch resume [id\|last]` | List or resume saved conversations. |
| `orch version` | Show version and which optional extras are installed. |

Global flags: `--plain` (disable Rich), `--no-color`, `--auto`/`--yolo` (autonomous), `--version`.

### Examples

```bash
# Fix a bug end-to-end
orch fix "login fails when the password contains a colon"

# Plan a feature with the agent team, then carry it out and review it
orch plan "add rate limiting to the API" --execute

# Generate a commit message from staged changes
git add -A && orch git commit

# Review your staged changes (secret scan always runs, even without an LLM)
orch review staged
```

### Plugins

Drop a Python file into `~/.orchcli/plugins/` that defines tools with the
`@tool` decorator:

```python
# ~/.orchcli/plugins/deploy.py
from orchcli.plugins import tool

@tool(description="Deploy the current branch to staging.", mutating=True)
def deploy(environment: str = "staging") -> str:
    # ... your logic ...
    return f"Deployed to {environment}"
```

Then `orch plugins list` shows it and the agent can call it.

---

## Settings reference

| Key | Default | Meaning |
|---|---|---|
| `provider` | `ollama` | Active LLM provider. |
| `model` | (provider default) | Override the model name. |
| `temperature` | `0.2` | Sampling temperature. |
| `max_tokens` | `none` | Max output tokens. |
| `max_iterations` | `25` | Tool-loop iteration budget. |
| `auto_approve` | `false` | Skip approval prompts for mutating actions. |
| `stream` | `false` | Stream tokens as they arrive. |
| `audit` | `true` | Write actions to `~/.orchcli/audit.log`. |
| `plugins` | `true` | Load plugins from `~/.orchcli/plugins`. |
| `theme` | `dark` | UI theme. |

Set any of these with `orch config set <key> <value>`.

---

## Configuration

Settings live at `~/.orchcli/config.json` (override the directory with
`ORCHCLI_HOME`). API keys are **not** stored there — they are read from
environment variables at runtime.

```json
{
  "provider": "openai",
  "model": "gpt-4o",
  "temperature": 0.2,
  "max_iterations": 25,
  "auto_approve": false,
  "theme": "dark"
}
```

| Provider | API key env var | Notes |
|---|---|---|
| `ollama` | — | Local; set `OLLAMA_API_BASE` if not default. |
| `openai` | `OPENAI_API_KEY` | |
| `anthropic` | `ANTHROPIC_API_KEY` | |
| `gemini` | `GEMINI_API_KEY` | |
| `openrouter` | `OPENROUTER_API_KEY` | |
| `deepseek` | `DEEPSEEK_API_KEY` | |
| `mistral` | `MISTRAL_API_KEY` | |
| `groq` | `GROQ_API_KEY` | |
| `together` | `TOGETHER_API_KEY` | |
| `openai-compatible` | `OPENAI_COMPATIBLE_API_KEY` | Set `OPENAI_COMPATIBLE_BASE_URL`. |

---

## Architecture

```
User request
   -> Agent (orchestrator)
       -> Provider (LiteLLM)            # decides which tool to call
       -> Tool execution (with approval)
       -> Result fed back to the model
   -> repeat until the model returns a final answer
```

```
orchcli/
├── cli/           # argparse entry point + command implementations
├── agent/         # orchestrator (tool loop), memory, planner, multi-agent team
├── providers/     # provider abstraction + LiteLLM adapter (streaming + tool calls)
├── tools/         # read/write/edit_file, list_directory, search_files, run_command, git tools
├── context/       # project scanner, file summarizer, token budgeting
├── config/        # settings + provider catalog
├── prompts/       # system + role prompts (planner/coder/reviewer/security/docs/fix/review/commit)
├── gitutils.py    # dependency-free git CLI wrapper
├── secrets_scan.py# static secret scanner
├── plugins.py     # @tool decorator + plugin loader
├── audit.py       # append-only audit log
├── ui.py          # Rich-or-plaintext terminal UI (diffs, tables, streaming)
├── tui.py         # arrow-key menus + slash-aware input (raw TTY, with fallbacks)
└── security.py    # command risk classification
```

### Tools

Every tool exposes an OpenAI/LiteLLM-compatible function schema and a
`run()` method. Mutating tools (`write_file`, `edit_file`, `run_command`,
`git_commit`) are gated by an approval callback so you stay in control.

### Security

- Destructive commands (`rm -rf`, `mkfs`, `shutdown`, force pushes, piping
  remote scripts to a shell, …) are **blocked**.
- Other mutating commands are classified as **caution** and require
  confirmation (unless `auto_approve` is on).
- Read-only commands run without prompting.

---

## Development

```bash
pip install -e '.[dev]'
pytest
```

The core modules (tools, security, scanner, agent loop, config) are
dependency-free and fully unit-tested.

---

## Roadmap

- **Phase 1 - MVP (done):** chat, provider selection, project analysis,
  file/dir/search/command tools, config, security, conversation persistence.
- **Phase 2 - Coding assistant (done):** `edit_file` with diffs, token
  streaming, autonomous `orch fix`.
- **Phase 3 - Git intelligence (done):** `orch git status/diff/log/commit`
  with generated commit messages, `orch review` with secret scanning.
- **Phase 4 - Advanced agents (done):** planner / coder / reviewer / security /
  documentation team via `orch plan`, plugin system, audit log, context
  summarization.

### Future
- Vector-based long-term memory and semantic project indexing.
- MCP server support and remote/distributed execution.
- IDE integrations.

---

## License

MIT
