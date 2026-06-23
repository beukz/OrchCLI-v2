"""Tests for the credential store and model catalogs."""

from orchcli.config.settings import (
    PROVIDER_CATALOG,
    Settings,
    delete_credential,
    load_credentials,
    save_credential,
)


def test_save_and_load_credential(tmp_path):
    path = tmp_path / "credentials.json"
    save_credential("OPENAI_API_KEY", "sk-abc", path)
    creds = load_credentials(path)
    assert creds["OPENAI_API_KEY"] == "sk-abc"


def test_credential_file_permissions(tmp_path):
    path = tmp_path / "credentials.json"
    save_credential("X_KEY", "v", path)
    mode = path.stat().st_mode & 0o777
    assert mode == 0o600


def test_delete_credential(tmp_path):
    path = tmp_path / "credentials.json"
    save_credential("A", "1", path)
    save_credential("B", "2", path)
    assert delete_credential("A", path) is True
    assert load_credentials(path) == {"B": "2"}
    assert delete_credential("missing", path) is False


def test_load_missing_returns_empty(tmp_path):
    assert load_credentials(tmp_path / "nope.json") == {}


def test_api_key_prefers_env_over_store(tmp_path, monkeypatch):
    # Point the store at our temp path via ORCHCLI_HOME.
    monkeypatch.setenv("ORCHCLI_HOME", str(tmp_path))
    save_credential("OPENAI_API_KEY", "from-store", tmp_path / "credentials.json")
    s = Settings(provider="openai")
    # No env set yet -> store value used.
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert s.api_key() == "from-store"
    # Env set -> env wins.
    monkeypatch.setenv("OPENAI_API_KEY", "from-env")
    assert s.api_key() == "from-env"


def test_all_providers_have_models():
    for name, spec in PROVIDER_CATALOG.items():
        assert isinstance(spec.common_models, tuple)
        assert len(spec.common_models) >= 1, name
        # The default model should generally be offered in the catalog.
        # (not strictly required, but a good sanity check for most providers)
