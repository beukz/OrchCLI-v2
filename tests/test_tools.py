"""Tests for the built-in tools and registry."""

import pytest

from orchcli.tools import (
    ListDirectoryTool,
    ReadFileTool,
    RunCommandTool,
    SearchFilesTool,
    WriteFileTool,
    build_default_registry,
)
from orchcli.tools.base import ToolRegistry


def test_write_then_read_roundtrip(tmp_path):
    target = tmp_path / "hello.txt"
    write = WriteFileTool()
    result = write.execute({"path": str(target), "content": "line1\nline2\n"})
    assert result.ok
    assert target.read_text() == "line1\nline2\n"

    read = ReadFileTool()
    read_result = read.execute({"path": str(target)})
    assert read_result.ok
    assert "line1" in read_result.output
    assert "line2" in read_result.output


def test_read_missing_file_fails():
    result = ReadFileTool().execute({"path": "/nonexistent/file/xyz.txt"})
    assert not result.ok
    assert "not found" in (result.error or "").lower()


def test_read_line_range(tmp_path):
    target = tmp_path / "f.txt"
    target.write_text("\n".join(f"l{i}" for i in range(1, 11)))
    result = ReadFileTool().execute({"path": str(target), "start_line": 3, "end_line": 5})
    assert "l3" in result.output and "l5" in result.output
    assert "l1\n" not in result.output


def test_list_directory(tmp_path):
    (tmp_path / "a.py").write_text("x = 1")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.py").write_text("y = 2")
    result = ListDirectoryTool().execute({"path": str(tmp_path)})
    assert result.ok
    assert "a.py" in result.output
    assert "sub/" in result.output


def test_search_files(tmp_path):
    (tmp_path / "code.py").write_text("def login():\n    pass\n")
    (tmp_path / "other.py").write_text("def logout():\n    pass\n")
    result = SearchFilesTool().execute({"pattern": "def login", "path": str(tmp_path)})
    assert result.ok
    assert "code.py" in result.output
    assert result.metadata["count"] == 1


def test_missing_required_argument():
    result = ReadFileTool().execute({})  # no path
    assert not result.ok
    assert "path" in (result.error or "")


def test_run_command_blocks_dangerous():
    tool = RunCommandTool(auto_approve=True)
    result = tool.execute({"command": "rm -rf /"})
    assert not result.ok
    assert "blocked" in (result.error or "").lower()


def test_run_command_safe_executes():
    tool = RunCommandTool(auto_approve=True)
    result = tool.execute({"command": "echo orchcli-test"})
    assert result.ok
    assert "orchcli-test" in result.output


def test_run_command_requires_approval_when_not_auto():
    denials = []

    def approver(tool, args):
        denials.append(args)
        return False

    tool = RunCommandTool(approver=approver, auto_approve=False)
    result = tool.execute({"command": "pip install requests"})
    assert not result.ok
    assert "not approved" in (result.error or "").lower()
    assert denials  # approver was consulted


def test_registry_registration_and_schemas():
    registry = build_default_registry()
    # 6 core tools (read/write/edit/list/search/run) + 4 git tools.
    assert len(registry) == 10
    core = {"read_file", "write_file", "edit_file", "list_directory", "search_files", "run_command"}
    assert core.issubset(set(registry.names()))
    assert {"git_status", "git_diff", "git_log", "git_commit"}.issubset(set(registry.names()))
    schemas = registry.schemas()
    assert all(s["type"] == "function" for s in schemas)
    names = {s["function"]["name"] for s in schemas}
    assert "write_file" in names


def test_registry_without_git():
    registry = build_default_registry(include_git=False)
    assert len(registry) == 6
    assert not any(n.startswith("git_") for n in registry.names())


def test_registry_rejects_duplicate():
    registry = ToolRegistry()
    registry.register(ReadFileTool())
    with pytest.raises(ValueError):
        registry.register(ReadFileTool())


def test_tool_schema_required_fields():
    schema = WriteFileTool().to_schema()
    params = schema["function"]["parameters"]
    assert "path" in params["required"]
    assert "content" in params["required"]
    assert "create_dirs" not in params["required"]  # has a default
