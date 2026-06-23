"""Tests for the git utilities (require the git CLI)."""

import subprocess

import pytest

from orchcli import gitutils

pytestmark = pytest.mark.skipif(not gitutils.git_available(), reason="git not installed")


@pytest.fixture
def repo(tmp_path, monkeypatch):
    # Deterministic identity so commits succeed without global config.
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Test")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "test@example.com")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "Test")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "test@example.com")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    return tmp_path


def test_is_repo(repo, tmp_path):
    assert gitutils.is_repo(str(repo))


def test_not_a_repo(tmp_path):
    assert not gitutils.is_repo(str(tmp_path / "nope"))


def test_status_untracked_then_commit(repo):
    (repo / "a.txt").write_text("hello\n")
    status = gitutils.status(str(repo))
    assert not status.clean
    assert any(f.untracked for f in status.files)

    gitutils.add(["a.txt"], str(repo))
    staged = gitutils.status(str(repo))
    assert staged.staged_files

    gitutils.commit("feat: add a", str(repo))
    after = gitutils.status(str(repo))
    assert after.clean


def test_diff_shows_changes(repo):
    (repo / "a.txt").write_text("one\n")
    gitutils.add(["a.txt"], str(repo))
    gitutils.commit("init", str(repo))
    (repo / "a.txt").write_text("two\n")
    diff = gitutils.diff(str(repo))
    assert "-one" in diff
    assert "+two" in diff


def test_log_after_commit(repo):
    (repo / "a.txt").write_text("x\n")
    gitutils.add(["a.txt"], str(repo))
    gitutils.commit("init commit", str(repo))
    log = gitutils.log(str(repo))
    assert "init commit" in log


def test_status_on_non_repo_raises(tmp_path):
    with pytest.raises(gitutils.GitError):
        gitutils.status(str(tmp_path / "definitely-not-a-repo"))
