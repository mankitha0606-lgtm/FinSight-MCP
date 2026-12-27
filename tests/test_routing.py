import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import evaluate
from routing import ROUTES, select_servers

AVAILABLE = {name: {"command": "python", "args": [f"{name}_server.py"]} for name in ROUTES}


def test_every_evaluation_question_gets_the_server_it_needs():
    for name, question, expected_tool in evaluate.CASES:
        needed = expected_tool.split("_")[0]
        assert needed in select_servers(question, AVAILABLE), f"{name}: {needed} was not selected"


def test_most_questions_start_only_a_few_servers():
    for name, question, _ in evaluate.CASES:
        assert len(select_servers(question, AVAILABLE)) <= 4, name


def test_an_unrecognised_question_gets_every_server():
    assert select_servers("Tell me something nice", AVAILABLE) == AVAILABLE


def test_the_configs_are_passed_through_unchanged():
    chosen = select_servers("What is my capital gains tax?", AVAILABLE)
    assert chosen == {"tax": AVAILABLE["tax"]}


def test_data_quality_and_claim_questions_reach_their_servers():
    assert list(select_servers("How reliable is the data for INFY.NS?", AVAILABLE)) == ["reliability"]
    assert "investigation" in select_servers("Investigate this claim: INFY.NS revenue rose 8%", AVAILABLE)