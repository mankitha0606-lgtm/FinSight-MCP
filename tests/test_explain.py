import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import explain_server as e


def test_daily_changes():
    assert e.daily_changes({"2020-01-01": 100, "2020-01-02": 110, "2020-01-03": 99}) == {
        "2020-01-02": 10.0, "2020-01-03": -10.0}


def test_claim_verdicts():
    assert e.judge(40, 39) == "consistent"
    assert e.judge(40, 36) == "roughly consistent"
    assert e.judge(40, 10) == "not consistent"


def test_headlines_near_a_date():
    assert e.is_near("2020-01-02T10:00:00Z", date(2020, 1, 1), 2)
    assert not e.is_near("2020-01-09T10:00:00Z", date(2020, 1, 1), 2)
    assert not e.is_near(None, date(2020, 1, 1), 2)


def test_return_claim_uses_actual_prices(monkeypatch):
    monkeypatch.setattr(e, "fetch_prices", lambda t, p: {"2020-01-01": 100.0, "2020-06-01": 125.0})
    result = e.check_return_claim("infy.ns", 40, "1y")
    assert result["actual_return_pct"] == 25.0
    assert result["verdict"] == "not consistent"


def test_bad_inputs():
    with pytest.raises(ValueError):
        e.check_return_claim("X", 10, "5y")
    with pytest.raises(ValueError):
        e.find_big_moves("X", "3mo", 50)


def test_peer_moves_and_sector_context(monkeypatch):
    days = {"2020-01-01": 100.0, "2020-01-02": 97.0}
    monkeypatch.setattr(e, "closed_prices", lambda t, p: days)
    peers = e.peer_moves("INFY.NS", "2020-01-02")
    assert set(peers) == {"TCS.NS", "WIPRO.NS", "HCLTECH.NS", "TECHM.NS"}
    assert all(v == -3.0 for v in peers.values())
    assert e.peer_moves("UNKNOWN.NS", "2020-01-02") is None


def test_comparison_sentences_get_the_direction_right():
    assert e.compare_text(-3.12, -2.71, "the peer median") == "0.41 points worse than the peer median"
    assert e.compare_text(-1.0, -2.0, "the market") == "1.0 points better than the market"
    assert e.compare_text(-1.0, None, "the market") is None


def test_pattern_label():
    assert e.pattern(-3.12, -0.9, -2.71) == "similar to its peers, but not the market"
    assert e.pattern(-1.0, -0.9, -5.0) == "similar to the market, but not its peers"
    assert e.pattern(-5.0, -0.9, -1.0) == "different from both the market and its peers"


def test_summary_text_is_written_by_code(monkeypatch):
    days = ["2025-01-01", "2025-01-02", "2025-01-03"]
    data = {"INFY.NS": [100, 101, 97.85], "TCS.NS": [100, 100.5, 97.9], "WIPRO.NS": [100, 100.8, 97.95],
            "HCLTECH.NS": [100, 101, 96.6], "TECHM.NS": [100, 101, 99.6], "^NSEI": [100, 100.2, 99.3]}
    monkeypatch.setattr(e, "fetch_prices", lambda t, p: dict(zip(days, data[t])))
    monkeypatch.setattr(e, "fetch_headlines", lambda t, c: [])
    text = e.explain_move("INFY.NS", "2025-01-03")["summary_text"]
    assert text.startswith("INFY.NS changed -3.12% on 2025-01-03; the market changed")
    assert "similar to its peers, but not the market" in text