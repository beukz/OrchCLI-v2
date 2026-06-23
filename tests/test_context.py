"""Tests for tokenizer and summarizer."""

from orchcli.context.summarizer import summarize_file, summarize_project
from orchcli.context.tokenizer import estimate_tokens, fit_to_budget


def test_estimate_tokens_monotonic():
    assert estimate_tokens("") == 0
    short = estimate_tokens("hello")
    longer = estimate_tokens("hello " * 100)
    assert longer > short


def test_fit_to_budget_keeps_system_and_recent():
    messages = [{"role": "system", "content": "S" * 40}]
    for i in range(20):
        messages.append({"role": "user", "content": f"message number {i} " * 20})
    trimmed = fit_to_budget(messages, max_tokens=200)
    assert trimmed[0]["role"] == "system"
    assert len(trimmed) < len(messages)
    # the most recent message is preserved
    assert trimmed[-1]["content"] == messages[-1]["content"]


def test_fit_to_budget_noop_when_small():
    messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "hi"}]
    assert fit_to_budget(messages, max_tokens=10_000) == messages


def test_summarize_python_file(tmp_path):
    f = tmp_path / "mod.py"
    f.write_text('"""Auth helpers."""\n\ndef login():\n    pass\n\nclass Session:\n    pass\n')
    summary = summarize_file(f)
    assert "Auth helpers" in summary
    assert "login()" in summary
    assert "class Session" in summary


def test_summarize_generic_file(tmp_path):
    f = tmp_path / "notes.txt"
    f.write_text("# Important note\nrest of content\n")
    assert "Important note" in summarize_file(f)


def test_summarize_project(tmp_path):
    (tmp_path / "a.py").write_text('"""Module A."""\ndef f():\n    pass\n')
    (tmp_path / "b.py").write_text('"""Module B."""\n')
    summaries = summarize_project(tmp_path)
    assert "a.py" in summaries
    assert "Module A" in summaries["a.py"]
