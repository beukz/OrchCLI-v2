"""Tests for the edit_file tool."""

from orchcli.tools.edit_file import EditFileTool, unified_diff


def test_edit_replaces_unique_string(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("x = 1\ny = 2\n")
    result = EditFileTool().execute({"path": str(f), "old_str": "y = 2", "new_str": "y = 3"})
    assert result.ok
    assert f.read_text() == "x = 1\ny = 3\n"
    assert "diff" in result.metadata


def test_edit_missing_string_fails(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("x = 1\n")
    result = EditFileTool().execute({"path": str(f), "old_str": "nope", "new_str": "z"})
    assert not result.ok
    assert "not found" in (result.error or "").lower()


def test_edit_non_unique_requires_replace_all(tmp_path):
    f = tmp_path / "a.py"
    f.write_text("a\na\na\n")
    result = EditFileTool().execute({"path": str(f), "old_str": "a", "new_str": "b"})
    assert not result.ok
    assert "unique" in (result.error or "").lower()

    ok = EditFileTool().execute(
        {"path": str(f), "old_str": "a", "new_str": "b", "replace_all": True}
    )
    assert ok.ok
    assert f.read_text() == "b\nb\nb\n"
    assert ok.metadata["replacements"] == 3


def test_edit_missing_file(tmp_path):
    result = EditFileTool().execute({"path": str(tmp_path / "nope"), "old_str": "a", "new_str": "b"})
    assert not result.ok


def test_unified_diff_helper():
    diff = unified_diff("a\nb\n", "a\nc\n", path="f.txt")
    assert "-b" in diff
    assert "+c" in diff
