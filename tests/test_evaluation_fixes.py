"""Tests for problems found by the evaluation run of 27 December 2026."""
import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import agent
import report
from market_server import clean_period
from test_agent import FakeAdapter


def test_one_server_still_gives_prefixed_tool_names(monkeypatch):
    def fake_create_agent(model, tools, **kwargs):
        async def ainvoke(payload):
            agent.latest.tool_results.append(("summarize_capital_gains", {}, "{}"))
            return {"messages": [SimpleNamespace(text="done")]}
        return SimpleNamespace(ainvoke=ainvoke)

    monkeypatch.setattr(agent, "MCPAdapter", FakeAdapter)
    monkeypatch.setattr(agent, "create_agent", fake_create_agent)
    agent.latest.tool_results.clear()
    asyncio.run(agent.ask("What are my capital gains and tax?", model=object()))
    assert [name for name, _, _ in agent.latest.tool_results] == ["tax_summarize_capital_gains"]


def test_periods_written_in_words_are_understood():
    assert clean_period("1 year") == "1y" and clean_period("3 months") == "3mo"
    assert clean_period("5d") == "5d"
    with pytest.raises(ValueError, match="period"):
        clean_period("last year")


def test_a_changed_amount_is_reported():
    question = "Starting with Rs 100000, how likely am I to reach Rs 5000000?"
    results = [("goal_plan_goal", {"initial_amount": 100000, "target_amount": 500000}, "{}")]
    assert report.missing_amounts(question, results) == ["5000000"]
    results[0][1]["target_amount"] = 5000000
    assert report.missing_amounts(question, results) == []
    assert report.missing_amounts("Can I reach Rs 50 lakh?", results) == []
