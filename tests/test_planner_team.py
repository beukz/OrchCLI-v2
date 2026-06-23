"""Tests for plan parsing and the multi-agent team (with a fake provider)."""

from orchcli.agent.planner import Plan, Planner, parse_plan
from orchcli.agent.team import Team
from orchcli.providers.base import AssistantResponse, Provider


def test_parse_plan_json():
    text = '[{"title": "Step one", "detail": "do x"}, {"title": "Step two"}]'
    plan = parse_plan("task", text)
    assert len(plan.steps) == 2
    assert plan.steps[0].title == "Step one"
    assert plan.steps[0].detail == "do x"


def test_parse_plan_json_in_code_fence():
    text = "```json\n[{\"title\": \"A\"}]\n```"
    plan = parse_plan("t", text)
    assert len(plan.steps) == 1
    assert plan.steps[0].title == "A"


def test_parse_plan_numbered_list():
    text = "1. First step - do this\n2. Second step\n3) Third step"
    plan = parse_plan("t", text)
    assert len(plan.steps) == 3
    assert plan.steps[0].title == "First step"
    assert plan.steps[0].detail == "do this"


def test_parse_plan_bulleted():
    text = "- alpha\n* beta\n• gamma"
    plan = parse_plan("t", text)
    assert [s.title for s in plan.steps] == ["alpha", "beta", "gamma"]


def test_parse_plan_empty():
    assert parse_plan("t", "").steps == []
    assert not Plan(task="t")


def test_plan_to_text():
    plan = parse_plan("t", "1. do x\n2. do y")
    text = plan.to_text()
    assert "1. do x" in text
    assert "2. do y" in text


class FakeProvider(Provider):
    """Returns a plan first, then short answers for every subsequent call."""

    def __init__(self):
        self.call_count = 0

    def chat(self, messages, tools=None):
        self.call_count += 1
        if self.call_count == 1:
            return AssistantResponse(content='[{"title": "Do the thing"}]')
        return AssistantResponse(content="done")


def test_planner_uses_provider():
    planner = Planner(FakeProvider())
    plan = planner.plan("build a feature")
    assert len(plan.steps) == 1
    assert plan.steps[0].title == "Do the thing"


def test_team_plan_only():
    team = Team(FakeProvider(), auto_approve=True)
    result = team.run("build", execute=False)
    assert len(result.plan.steps) == 1
    assert result.step_outcomes == []


def test_team_execute_and_review():
    progress = []
    team = Team(
        FakeProvider(),
        auto_approve=True,
        on_progress=lambda phase, msg: progress.append(phase),
    )
    result = team.run("build", execute=True, review=True)
    assert len(result.step_outcomes) == 1
    assert result.review == "done"
    assert "planner" in progress and "coder" in progress and "reviewer" in progress
