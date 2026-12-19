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