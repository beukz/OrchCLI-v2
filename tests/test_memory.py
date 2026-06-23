"""Tests for conversation memory persistence."""

from orchcli.agent.memory import Conversation, list_conversations


def test_conversation_save_and_load(tmp_path):
    convo = Conversation(title="Untitled session")
    convo.set_system("rules")
    convo.add({"role": "user", "content": "Fix the login bug please"})
    convo.add({"role": "assistant", "content": "Sure"})
    path = convo.save(tmp_path)
    assert path.exists()

    loaded = Conversation.load(convo.id, tmp_path)
    assert loaded.id == convo.id
    assert loaded.messages[0]["role"] == "system"
    assert loaded.user_turns() == 1
    # Title auto-derived from the first user message on save.
    assert "Fix the login bug" in loaded.title


def test_set_system_keeps_single_system_message():
    convo = Conversation()
    convo.set_system("a")
    convo.add({"role": "user", "content": "hi"})
    convo.set_system("b")
    systems = [m for m in convo.messages if m["role"] == "system"]
    assert len(systems) == 1
    assert systems[0]["content"] == "b"
    assert convo.messages[0]["role"] == "system"


def test_list_conversations_sorted(tmp_path):
    c1 = Conversation(title="first")
    c1.add({"role": "user", "content": "one"})
    c1.save(tmp_path)
    c2 = Conversation(title="second")
    c2.add({"role": "user", "content": "two"})
    c2.updated_at = c1.updated_at + 100
    c2.save(tmp_path)

    listed = list_conversations(tmp_path)
    assert len(listed) == 2
    assert listed[0].updated_at >= listed[1].updated_at
