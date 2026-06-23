"""Tests for the agent orchestration loop using a fake provider."""

from orchcli.agent import Agent, Conversation, EventKind
from orchcli.agent.orchestrator import AgentEvent
from orchcli.providers.base import AssistantResponse, Provider, ToolCall
from orchcli.tools import build_default_registry


class ScriptedProvider(Provider):
    """A provider that returns a predetermined sequence of responses."""

    name = "scripted"

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def chat(self, messages, tools=None):
        self.calls.append(list(messages))
        if self._responses:
            return self._responses.pop(0)
        return AssistantResponse(content="done")


def test_plain_answer_no_tools():
    provider = ScriptedProvider([AssistantResponse(content="Hello there")])
    agent = Agent(provider, build_default_registry(), system_prompt="sys")
    result = agent.run("hi")
    assert result.content == "Hello there"
    assert result.stopped_reason == "completed"
    assert result.iterations == 1


def test_tool_call_then_answer(tmp_path):
    target = tmp_path / "note.txt"
    responses = [
        AssistantResponse(
            tool_calls=[
                ToolCall(id="c1", name="write_file", arguments={"path": str(target), "content": "hi"})
            ]
        ),
        AssistantResponse(content="I created the file."),
    ]
    provider = ScriptedProvider(responses)
    agent = Agent(
        provider,
        build_default_registry(),
        system_prompt="sys",
        auto_approve=True,
    )
    result = agent.run("create note")
    assert result.stopped_reason == "completed"
    assert target.read_text() == "hi"
    assert result.iterations == 2
    # The tool result should have been appended to the conversation.
    roles = [m["role"] for m in agent.conversation.messages]
    assert "tool" in roles


def test_mutating_tool_declined_by_approver(tmp_path):
    target = tmp_path / "blocked.txt"
    responses = [
        AssistantResponse(
            tool_calls=[
                ToolCall(id="c1", name="write_file", arguments={"path": str(target), "content": "x"})
            ]
        ),
        AssistantResponse(content="ok, skipped"),
    ]
    provider = ScriptedProvider(responses)
    agent = Agent(
        provider,
        build_default_registry(),
        system_prompt="sys",
        approver=lambda tool, args: False,  # always decline
        auto_approve=False,
    )
    result = agent.run("write please")
    assert not target.exists()
    assert result.stopped_reason == "completed"


def test_max_iterations_guard():
    # Provider always asks for a tool call -> never terminates on its own.
    looping = AssistantResponse(
        tool_calls=[ToolCall(id="c", name="list_directory", arguments={"path": "."})]
    )

    class Loop(Provider):
        def chat(self, messages, tools=None):
            return looping

    agent = Agent(
        Loop(),
        build_default_registry(),
        system_prompt="sys",
        max_iterations=3,
        auto_approve=True,
    )
    result = agent.run("loop")
    assert result.stopped_reason == "max_iterations"
    assert result.iterations == 3


def test_events_emitted():
    events = []
    provider = ScriptedProvider([AssistantResponse(content="hi")])
    agent = Agent(
        provider,
        build_default_registry(),
        system_prompt="sys",
        on_event=events.append,
    )
    agent.run("x")
    kinds = {e.kind for e in events}
    assert EventKind.ASSISTANT in kinds
    assert EventKind.FINISHED in kinds


def test_system_prompt_is_first_message():
    provider = ScriptedProvider([AssistantResponse(content="hi")])
    agent = Agent(provider, build_default_registry(), system_prompt="SYSTEM-RULES")
    agent.run("x")
    assert agent.conversation.messages[0]["role"] == "system"
    assert agent.conversation.messages[0]["content"] == "SYSTEM-RULES"
