import asyncio
import sys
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
    assert agent.LAST["servers"] == ["tax"] and agent.LAST["tools"] == 2
    assert agent.LAST["total"] >= agent.LAST["startup"] >= 0


def test_the_model_is_built_with_the_speed_settings():
    model = agent.make_model()
    assert model.reasoning is False and model.keep_alive == "30m" and model.temperature == 0
    assert model.num_ctx == 8192 and model.num_predict == 1500


def test_every_server_name_has_a_route():
    from routing import ROUTES
    assert set(agent.SERVER_NAMES) == set(ROUTES)