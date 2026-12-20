import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import goal_server as g


def test_without_volatility_the_simulation_equals_the_formula():
    final = g.simulate(5000, 10, 100_000, 10, 0, sims=5)
    assert final[0] == pytest.approx(g.future_value(5000, 10, 100_000, 10), rel=1e-9)


def test_zero_return_is_simple_addition():
    assert g.future_value(1000, 2, 5000, 0) == 5000 + 1000 * 24


def test_sip_needed_reaches_the_target():
    sip = g.sip_needed(1_000_000, 10, 0, 10)
    assert g.future_value(sip, 10, 0, 10) == pytest.approx(1_000_000, rel=1e-9)
    assert g.sip_needed(1000, 5, 5000, 10) == 0   # the lump sum alone is enough


def test_same_inputs_give_the_same_answer():
    a = g.plan_goal(2_000_000, 15, 8000)
    b = g.plan_goal(2_000_000, 15, 8000)
    assert a == b


def test_more_saving_gives_a_higher_chance():
    low = g.plan_goal(2_000_000, 15, 5000)["chance_of_reaching_target_pct"]
    high = g.plan_goal(2_000_000, 15, 9000)["chance_of_reaching_target_pct"]
    assert high > low
    result = g.plan_goal(2_000_000, 15, 8000)
    assert result["outcome_p10"] < result["outcome_median"] < result["outcome_p90"]
    assert "not a prediction" in result["summary_text"]


def test_bad_inputs_are_rejected():
    for args in [(0, 10, 1000), (1000, 0, 1000), (1000, 10, 0)]:
        with pytest.raises(ValueError):
            g.plan_goal(*args)
    with pytest.raises(ValueError):
        g.plan_goal(1000, 10, 100, expected_return_pct=40)