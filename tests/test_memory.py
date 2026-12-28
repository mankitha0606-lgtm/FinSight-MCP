import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import agent
from routing import select_servers

AVAILABLE = {name: {} for name in agent.SERVER_NAMES}


def test_a_follow_up_uses_the_servers_of_the_earlier_question():
    earlier = ["What is the recent news sentiment for INFY.NS?"]
    assert list(select_servers("and TCS.NS?", AVAILABLE, earlier)) == ["news"]
    assert list(select_servers("What about tax?", AVAILABLE, earlier)) == ["tax"]
    assert len(select_servers("hello", AVAILABLE, ["hi"])) == len(AVAILABLE)


def test_only_the_last_few_exchanges_are_sent_and_long_answers_are_cut():
    history = [(f"question {n}", "x" * 5000) for n in range(6)]
    messages = agent.messages_for("and now?", history)
    assert [m["role"] for m in messages] == ["user", "assistant"] * agent.MEMORY_TURNS + ["user"]
    assert messages[0]["content"] == "question 3" and messages[-1]["content"] == "and now?"
    assert len(messages[1]["content"]) == agent.MEMORY_CHARS


def test_the_first_question_is_sent_alone():
    assert agent.messages_for("hi") == [{"role": "user", "content": "hi"}]
