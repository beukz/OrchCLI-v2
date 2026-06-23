"""ORCHCLI configuration.

Uses only the standard library so the core is dependency-free. Settings are
persisted as JSON under ``~/.orchcli/config.json``. API keys are never written
to disk by default; they are resolved from environment variables at runtime.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional


# --------------------------------------------------------------------------- #
# Provider catalog
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ProviderSpec:
    """Static description of a supported LLM provider.

    ``litellm_prefix`` is prepended to the model name to build the fully
    qualified model identifier understood by LiteLLM (e.g. ``ollama/llama3``).
    """

    name: str
    litellm_prefix: str
    default_model: str
    api_key_env: Optional[str] = None
    base_url_env: Optional[str] = None
    default_base_url: Optional[str] = None
    requires_api_key: bool = True
    common_models: tuple[str, ...] = ()

    def qualified_model(self, model: str) -> str:
        """Return the LiteLLM-qualified model identifier for ``model``."""
        if not self.litellm_prefix:
            return model
        if model.startswith(f"{self.litellm_prefix}/"):
            return model
        return f"{self.litellm_prefix}/{model}"


PROVIDER_CATALOG: dict[str, ProviderSpec] = {
    "ollama": ProviderSpec(
        name="ollama",
        litellm_prefix="ollama",
        default_model="llama3.1",
        base_url_env="OLLAMA_API_BASE",
        default_base_url="http://localhost:11434",
        requires_api_key=False,
        common_models=(
            "llama3.1",
            "llama3.2",
            "qwen2.5-coder",
            "deepseek-coder-v2",
            "codellama",
            "mistral",
            "phi3",
        ),
    ),
    "openrouter": ProviderSpec(
        name="openrouter",
        litellm_prefix="openrouter",
        default_model="anthropic/claude-3.5-sonnet",
        api_key_env="OPENROUTER_API_KEY",
        common_models=(
            "anthropic/claude-3.5-sonnet",
            "anthropic/claude-3.7-sonnet",
            "openai/gpt-4o",
            "openai/gpt-4o-mini",
            "google/gemini-2.0-flash-001",
            "meta-llama/llama-3.3-70b-instruct",
            "deepseek/deepseek-chat",
        ),
    ),
    "openai": ProviderSpec(
        name="openai",
        litellm_prefix="openai",
        default_model="gpt-4o",
        api_key_env="OPENAI_API_KEY",
        common_models=(
            "gpt-4o",
            "gpt-4o-mini",
            "gpt-4.1",
            "gpt-4-turbo",
            "o1",
            "o1-mini",
            "gpt-3.5-turbo",
        ),
    ),
    "anthropic": ProviderSpec(
        name="anthropic",
        litellm_prefix="anthropic",
        default_model="claude-3-5-sonnet-latest",
        api_key_env="ANTHROPIC_API_KEY",
        common_models=(
            "claude-3-7-sonnet-latest",
            "claude-3-5-sonnet-latest",
            "claude-3-5-haiku-latest",
            "claude-3-opus-latest",
        ),
    ),
    "gemini": ProviderSpec(
        name="gemini",
        litellm_prefix="gemini",
        default_model="gemini-1.5-pro",
        api_key_env="GEMINI_API_KEY",
        common_models=(
            "gemini-2.0-flash",
            "gemini-1.5-pro",
            "gemini-1.5-flash",
        ),
    ),
    "deepseek": ProviderSpec(
        name="deepseek",
        litellm_prefix="deepseek",
        default_model="deepseek-chat",
        api_key_env="DEEPSEEK_API_KEY",
        common_models=(
            "deepseek-chat",
            "deepseek-reasoner",
            "deepseek-coder",
        ),
    ),
    "mistral": ProviderSpec(
        name="mistral",
        litellm_prefix="mistral",
        default_model="mistral-large-latest",
        api_key_env="MISTRAL_API_KEY",
        common_models=(
            "mistral-large-latest",
            "mistral-small-latest",
            "codestral-latest",
        ),
    ),
    "groq": ProviderSpec(
        name="groq",
        litellm_prefix="groq",
        default_model="llama-3.3-70b-versatile",
        api_key_env="GROQ_API_KEY",
        common_models=(
            "llama-3.3-70b-versatile",
            "llama-3.1-8b-instant",
            "mixtral-8x7b-32768",
            "gemma2-9b-it",
        ),
    ),
    "together": ProviderSpec(
        name="together",
        litellm_prefix="together_ai",
        default_model="meta-llama/Llama-3.3-70B-Instruct-Turbo",
        api_key_env="TOGETHER_API_KEY",
        common_models=(
            "meta-llama/Llama-3.3-70B-Instruct-Turbo",
            "meta-llama/Meta-Llama-3.1-8B-Instruct-Turbo",
            "Qwen/Qwen2.5-Coder-32B-Instruct",
            "mistralai/Mixtral-8x7B-Instruct-v0.1",
        ),
    ),
    "openai-compatible": ProviderSpec(
        name="openai-compatible",
        litellm_prefix="openai",
        default_model="gpt-3.5-turbo",
        api_key_env="OPENAI_COMPATIBLE_API_KEY",
        base_url_env="OPENAI_COMPATIBLE_BASE_URL",
        requires_api_key=False,
        common_models=(
            "gpt-3.5-turbo",
            "gpt-4o",
        ),
    ),
}


def supported_providers() -> list[str]:
    return list(PROVIDER_CATALOG.keys())


# --------------------------------------------------------------------------- #
# Persisted configuration
# --------------------------------------------------------------------------- #
@dataclass
class ProviderConfig:
    """Per-provider overrides persisted by the user."""

    model: Optional[str] = None
    base_url: Optional[str] = None


@dataclass
class Settings:
    """Top-level ORCHCLI settings."""

    provider: str = "ollama"
    model: Optional[str] = None  # overrides the provider default when set
    temperature: float = 0.2
    max_tokens: Optional[int] = None
    max_iterations: int = 25
    auto_approve: bool = False
    theme: str = "dark"
    stream: bool = False
    audit: bool = True
    plugins: bool = True
    providers: dict[str, ProviderConfig] = field(default_factory=dict)

    # -- derived helpers ---------------------------------------------------- #
    def provider_spec(self) -> ProviderSpec:
        if self.provider not in PROVIDER_CATALOG:
            raise ConfigError(
                f"Unknown provider '{self.provider}'. "
                f"Supported: {', '.join(supported_providers())}"
            )
        return PROVIDER_CATALOG[self.provider]

    def active_model(self) -> str:
        """Return the bare model name for the active provider."""
        spec = self.provider_spec()
        override = self.providers.get(self.provider)
        if self.model:
            return self.model
        if override and override.model:
            return override.model
        return spec.default_model

    def qualified_model(self) -> str:
        """Return the LiteLLM-qualified model identifier."""
        return self.provider_spec().qualified_model(self.active_model())

    def base_url(self) -> Optional[str]:
        spec = self.provider_spec()
        override = self.providers.get(self.provider)
        if override and override.base_url:
            return override.base_url
        if spec.base_url_env and os.environ.get(spec.base_url_env):
            return os.environ[spec.base_url_env]
        return spec.default_base_url

    def api_key(self) -> Optional[str]:
        spec = self.provider_spec()
        if not spec.api_key_env:
            return None
        env_value = os.environ.get(spec.api_key_env)
        if env_value:
            return env_value
        # Fall back to the on-disk credential store (written by `orch provider use`).
        return load_credentials().get(spec.api_key_env)

    def has_credentials(self) -> bool:
        spec = self.provider_spec()
        if not spec.requires_api_key:
            return True
        return bool(self.api_key())

    # -- serialization ------------------------------------------------------ #
    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        # Drop empty per-provider entries for a tidy file.
        data["providers"] = {
            k: {kk: vv for kk, vv in v.items() if vv is not None}
            for k, v in data["providers"].items()
        }
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Settings":
        providers_raw = data.get("providers", {}) or {}
        providers = {
            name: ProviderConfig(
                model=cfg.get("model"),
                base_url=cfg.get("base_url"),
            )
            for name, cfg in providers_raw.items()
        }
        known = {f.name for f in cls.__dataclass_fields__.values()}  # type: ignore[attr-defined]
        kwargs = {k: v for k, v in data.items() if k in known and k != "providers"}
        return cls(providers=providers, **kwargs)


class ConfigError(Exception):
    """Raised for invalid configuration."""


# --------------------------------------------------------------------------- #
# Persistence
# --------------------------------------------------------------------------- #
def config_dir() -> Path:
    override = os.environ.get("ORCHCLI_HOME")
    base = Path(override) if override else Path.home() / ".orchcli"
    return base


def config_path() -> Path:
    return config_dir() / "config.json"


def load_settings(path: Optional[Path] = None) -> Settings:
    """Load settings from disk, falling back to defaults when absent."""
    path = path or config_path()
    if not path.exists():
        return Settings()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise ConfigError(f"Failed to read config at {path}: {exc}") from exc
    return Settings.from_dict(data)


def save_settings(settings: Settings, path: Optional[Path] = None) -> Path:
    """Persist settings to disk, creating the directory if needed."""
    path = path or config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings.to_dict(), indent=2) + "\n", encoding="utf-8")
    return path


# --------------------------------------------------------------------------- #
# Credential store
# --------------------------------------------------------------------------- #
# API keys are kept out of config.json. When a user enters a key interactively
# we persist it here with owner-only permissions. Environment variables always
# take precedence over this file.
def credentials_path() -> Path:
    return config_dir() / "credentials.json"


def load_credentials(path: Optional[Path] = None) -> dict[str, str]:
    path = path or credentials_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): str(v) for k, v in data.items()}


def save_credential(env_name: str, value: str, path: Optional[Path] = None) -> Path:
    """Store (or update) a single credential keyed by its env-var name."""
    path = path or credentials_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    creds = load_credentials(path)
    creds[env_name] = value
    path.write_text(json.dumps(creds, indent=2) + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)  # owner read/write only
    except OSError:
        pass
    return path


def delete_credential(env_name: str, path: Optional[Path] = None) -> bool:
    path = path or credentials_path()
    creds = load_credentials(path)
    if env_name not in creds:
        return False
    del creds[env_name]
    path.write_text(json.dumps(creds, indent=2) + "\n", encoding="utf-8")
    return True
