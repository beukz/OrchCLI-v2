"""Tests for the audit log and plugin system."""

from orchcli.audit import AuditLog
from orchcli.plugins import load_plugins, register_plugins, tool
from orchcli.tools.base import ToolParameter, ToolRegistry, ToolResult


def test_audit_record_and_read(tmp_path):
    log = AuditLog(tmp_path / "audit.log")
    log.record("tool_executed", tool="read_file", ok=True)
    log.record("tool_declined", tool="run_command", args={"command": "rm -rf /"})
    entries = log.read()
    assert len(entries) == 2
    assert entries[0]["action"] == "tool_executed"
    assert entries[1]["tool"] == "run_command"


def test_audit_disabled_writes_nothing(tmp_path):
    path = tmp_path / "audit.log"
    log = AuditLog(path, enabled=False)
    log.record("tool_executed", tool="x")
    assert not path.exists()


def test_audit_truncates_large_values(tmp_path):
    log = AuditLog(tmp_path / "audit.log")
    log.record("tool_executed", blob="z" * 5000)
    entry = log.read()[0]
    assert "truncated" in entry["blob"]


def test_audit_clear(tmp_path):
    path = tmp_path / "audit.log"
    log = AuditLog(path)
    log.record("x")
    assert path.exists()
    log.clear()
    assert not path.exists()


def test_plugin_decorator_infers_parameters(tmp_path):
    plugin_file = tmp_path / "myplugin.py"
    plugin_file.write_text(
        "from orchcli.plugins import tool\n\n"
        "@tool(description='Greet a person.')\n"
        "def greet(name: str, loud: bool = False):\n"
        "    msg = f'Hello {name}'\n"
        "    return msg.upper() if loud else msg\n"
    )
    tools = load_plugins(tmp_path)
    assert len(tools) == 1
    greet = tools[0]
    assert greet.name == "greet"
    assert greet.description == "Greet a person."
    schema = greet.to_schema()["function"]["parameters"]
    assert "name" in schema["required"]
    assert "loud" not in schema["required"]  # has default
    result = greet.execute({"name": "Ada", "loud": True})
    assert result.ok
    assert result.output == "HELLO ADA"


def test_register_plugins_into_registry(tmp_path):
    plugin_file = tmp_path / "p.py"
    plugin_file.write_text(
        "from orchcli.plugins import tool\n\n"
        "@tool\n"
        "def ping():\n"
        "    return 'pong'\n"
    )
    registry = ToolRegistry()
    added = register_plugins(registry, tmp_path)
    assert added == ["ping"]
    assert "ping" in registry


def test_tool_returning_toolresult():
    @tool(name="custom_x", description="x")
    def _impl():
        return ToolResult.failure("boom")

    # The decorator registered a FunctionTool; fetch the last registered one.
    from orchcli.plugins import _REGISTERED

    ftool = next(t for t in _REGISTERED if t.name == "custom_x")
    res = ftool.execute({})
    assert not res.ok
    assert res.error == "boom"
