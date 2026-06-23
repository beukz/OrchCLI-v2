"""Tests for configuration loading, saving and provider resolution."""

import pytest

from orchcli.config.settings import (
    PROVIDER_CATALOG,
    ConfigError,
    Settings,
    load_settings,
    save_settings,
)


def test_defaults():
    s = Settings()
    assert s.provider == "ollama"
    assert s.temperature == 0.2
    assert not s.auto_approve


def test_qualified_model_for_providers():
    s = Settings(provider="openai", model="gpt-4o")
    assert s.qualified_model() == "openai/gpt-4o"

    s2 = Settings(provider="ollama", model="llama3.1")
    assert s2.qualified_model() == "ollama/llama3.1"

    s3 = Settings(provider="together", model="meta-llama/Llama-3.3-70B-Instruct-Turbo")
    assert s3.qualified_model() == "together_ai/meta-llama/Llama-3.3-70B-Instruct-Turbo"


def test_active_model_falls_back_to_default():
    s = Settings(provider="anthropic")
    assert s.active_model() == PROVIDER_CATALOG["anthropic"].default_model


def test_unknown_provider_raises():
    s = Settings(provider="does-not-exist")
    with pytest.raises(ConfigError):
        s.provider_spec()


def test_api_key_from_env(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-123")
    s = Settings(provider="openai")
    assert s.api_key() == "sk-test-123"
    assert s.has_credentials()


def test_ollama_needs_no_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    s = Settings(provider="ollama")
    assert s.has_credentials()  # local provider, no key required


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    s = Settings(provider="openrouter", temperature=0.7, auto_approve=True)
    save_settings(s, path)
    loaded = load_settings(path)
    assert loaded.provider == "openrouter"
    assert loaded.temperature == 0.7
    assert loaded.auto_approve is True


def test_load_missing_returns_defaults(tmp_path):
    loaded = load_settings(tmp_path / "absent.json")
    assert loaded.provider == "ollama"
