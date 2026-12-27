import asyncio
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import agent


class FakeAdapter:
    configs = []

    def __init__(self, config):
        FakeAdapter.configs.append(config)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def list_tools(self):
        return ["tool_a", "tool_b"]


def fake_create_agent(model, tools, **kwargs):
    async def ainvoke(payload):
        return {"messages": [SimpleNamespace(text="done")]}
    return SimpleNamespace(ainvoke=ainvoke)


def test_ask_starts_only_the_servers_the_question_needs(monkeypatch):
    monkeypatch.setattr(agent, "MCPAdapter", FakeAdapter)
    monkeypatch.setattr(agent, "create_agent", fake_create_agent)
    answer = asyncio.run(agent.ask("What are my capital gains and tax?", model=object()))
    assert answer == "done"
    assert list(FakeAdapter.configs[-1]["mcpServers"]) == ["tax"]
    stats = agent.latest.stats
    assert stats["servers"] == ["tax"] and stats["tools"] == 2
    assert stats["total"] >= stats["startup"] >= 0


def test_each_thread_keeps_its_own_tool_results():
    agent.latest.tool_results[:] = [("mine", {}, "1")]
    seen = []

    def other_visitor():
        seen.append(list(agent.latest.tool_results))
        agent.latest.tool_results.append(("theirs", {}, "2"))

    thread = threading.Thread(target=other_visitor)
    thread.start()
    thread.join()
    assert seen == [[]]
    assert agent.latest.tool_results == [("mine", {}, "1")]


def test_the_model_is_built_with_the_speed_settings():
    model = agent.make_model()
    assert model.reasoning is False and model.keep_alive == "30m" and model.temperature == 0
    assert model.num_ctx == 8192 and model.num_predict == 1500


def test_every_server_name_has_a_route():
    from routing import ROUTES
    assert set(agent.SERVER_NAMES) == set(ROUTES)


def test_every_server_file_exists():
    for name, config in agent.SERVERS["mcpServers"].items():
        assert Path(config["args"][0]).is_file(), f"{name}: {config['args'][0]} is missing"