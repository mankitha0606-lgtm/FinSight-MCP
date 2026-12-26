import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import contagion_server as contagion
import journal_server as journal
import liquidity_server as liquidity
import storage


def test_bad_quotes_are_not_used_as_a_spread():
    assert liquidity.quoted_spread(0.0, 1080.9) is None
    assert liquidity.quoted_spread(2544.2, 2396.0) is None
    assert liquidity.quoted_spread(99.9, 100.1) == 0.2


def test_bigger_positions_are_harder_to_sell():
    closes, volumes = [100 + i % 3 for i in range(100)], [1000.0] * 100
    small = liquidity.assess(closes, volumes, 10, 0.1, 0.1)
    large = liquidity.assess(closes, volumes, 10000, 0.1, 0.1)
    assert small["risk"] == "low" and large["risk"] == "high"
    assert large["normal"]["days_to_sell"] == 100
    assert large["stressed"]["slippage_pct"] >= large["normal"]["slippage_pct"]
    with pytest.raises(ValueError):
        liquidity.assess(closes[:10], volumes[:10], 1, 0.1, 0.1)


def days(prices):
    return {str(d.date()): p for d, p in zip(pd.date_range("2026-01-01", periods=len(prices)), prices)}


def decision(prices, exit_day=None, exit_price=None, **changes):
    dates = list(days(prices))
    exit_ = None if exit_day is None else {"date": dates[exit_day], "price": exit_price}
    return {"id": 1, "ticker": "X", "entry_date": dates[0], "entry_price": prices[0], "target_price": 120,
            "stop_price": 90, "horizon_date": dates[-1], "emotion": "calm", "exit": exit_, **changes}


def test_review_flags_early_exit_and_ignored_stop():
    rising = [100, 105, 110, 115, 125]
    result = journal.review(decision(rising, 1, 105), days(rising), {}, "2026-01-05")
    assert result["flags"] == ["early_exit"] and result["return_pct"] == 5.0
    falling = [100] + [85] * 10
    result = journal.review(decision(falling), days(falling), {}, "2026-01-11")
    assert result["flags"] == ["stop_ignored"] and result["outcome"] == "At or below stop"
    wrong = journal.review(decision(rising, entry_price=10), days(rising), {}, "2026-01-05")
    assert wrong["flags"] == [] and wrong["warnings"]


def test_patterns_need_repeats():
    one = {"id": 1, "flags": ["late_entry"], "entry_date": "2026-01-01", "status": "open",
           "return_pct": 1, "emotion": "calm"}
    assert journal.patterns([one]) == []
    assert "2 times" in journal.patterns([one, {**one, "id": 2}])[0]
    assert journal.most_in_30_days(["2026-01-01", "2026-01-20", "2026-03-01"]) == 2


def test_journal_keeps_the_original_plan(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    plan = ("X", "2026-01-01", 100, 5, "Growth", 120, 90, "2026-06-01")
    assert journal.record_decision(*plan)["id"] == 1
    journal.close_decision(1, "2026-02-01", 110, "Took profit")
    with pytest.raises(ValueError):
        journal.close_decision(1, "2026-03-01", 130, "Again")
    with pytest.raises(ValueError):
        journal.record_decision("X", "2026-01-01", 100, 5, "Growth", 80, 90, "2026-06-01")


def test_shared_market_moves_are_separated_from_direct_links(tmp_path, monkeypatch):
    index = pd.date_range("2025-01-03", periods=80, freq="W-FRI")
    market = pd.Series([((i * 7) % 11 - 5) / 100 for i in range(80)], index=index)
    own = pd.Series([((i * 5) % 13 - 6) / 100 for i in range(80)], index=index)
    result = contagion.statistics(own, own * 0.5, market, -10)
    assert result["estimated_move_pct"] == -5.0 and result["correlation_without_market"] == 1.0
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    with pytest.raises(ValueError):
        contagion.record_link("A", "B", "other", "x", " ")
