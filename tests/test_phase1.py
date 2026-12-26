import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import exposure_server as exposure
import reliability_server as reliability
import storage
import thesis_server as thesis


def status_of(checks, name):
    return next(c["status"] for c in checks if c["name"] == name)


def test_stale_and_missing_prices_are_flagged():
    history = [["2026-01-05", 100.0], ["2026-01-06", None], ["2026-01-07", 101.0]]
    checks = reliability.price_checks(history, date(2026, 3, 1))
    assert status_of(checks, "Price freshness") == "red"
    assert status_of(checks, "Missing prices") == "red"
    assert status_of(checks, "Historical coverage") == "red"


def test_currency_mismatch_is_a_warning():
    profile = {"currency": "INR", "financialCurrency": "USD"}
    checks = reliability.fundamental_checks(profile, [], date(2026, 1, 1))
    assert status_of(checks, "Currency consistency") == "yellow"
    assert status_of(checks, "Quarterly statements") == "red"


def test_disagreeing_figures_are_red():
    assert reliability.agreement("x", 10.0, 20.0, "b")["status"] == "red"
    assert reliability.agreement("x", None, 20.0, "b")["status"] == "unknown"


def test_judge_statuses():
    assert thesis.judge(None, None, ">=", 5)[0] == "insufficient_data"
    assert thesis.judge(4, 9, ">=", 5)[0] == "invalidated"
    assert thesis.judge(6, 9, ">=", 5)[0] == "weakening"
    assert thesis.judge(3, 4, "<=", 5)[0] == "strengthening"
    assert thesis.judge(6, 6.2, ">=", 5)[0] == "holding"


def test_year_on_year_growth_needs_the_same_quarter_last_year():
    quarters = [{"period_end": "2026-06-30", "revenue": 110.0, "operating_income": 22.0, "net_income": 11.0},
                {"period_end": "2025-06-30", "revenue": 100.0, "operating_income": 20.0, "net_income": 10.0}]
    assert thesis.quarterly_series("revenue_yoy_growth_pct", quarters) == [("2026-06-30", 10.0), ("2025-06-30", None)]
    assert thesis.quarterly_series("operating_margin_pct", quarters)[0] == ("2026-06-30", 20.0)


def test_thesis_is_saved_evaluated_and_history_kept_once(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    monkeypatch.setattr(thesis, "fetch_profile", lambda t: {"returnOnEquity": 0.3, "retrieved_at": "2026-01-01"})
    monkeypatch.setattr(thesis, "fetch_quarters", lambda t: [])
    monkeypatch.setattr(thesis, "fetch_headlines", lambda t, n: [])
    saved = thesis.record_thesis("infy.ns", "Returns stay high over time", [
        {"text": "ROE stays high", "metric": "return_on_equity_pct", "operator": ">=", "threshold": 25},
        {"text": "Guidance holds", "metric": "manual"},
    ])
    first = thesis.evaluate_thesis(saved["id"])
    thesis.evaluate_thesis(saved["id"])
    assert [a["status"] for a in first["assumptions"]] == ["holding", "insufficient_data"]
    assert first["health"] == "yellow"
    assert len(thesis.list_theses()["theses"][0]["history"]) == 1
    manual = saved["assumptions"][1]["id"]
    with pytest.raises(ValueError):
        thesis.review_assumption(saved["id"], manual, "holding", "note", "")
    thesis.review_assumption(saved["id"], manual, "invalidated", "Guidance was cut", "Q2 call")
    assert thesis.evaluate_thesis(saved["id"])["health"] == "red"


def test_concentration_and_effective_holdings():
    weights = {"A": 0.5, "B": 0.25, "C": 0.25}
    rows = exposure.concentration(weights, {"A": "Tech", "B": "Tech", "C": "Bank"})
    assert rows[0] == {"name": "Tech", "weight_pct": 75.0}
    assert exposure.effective_holdings(weights) == 2.67


def test_sensitivity_finds_a_real_link_and_needs_enough_weeks():
    index = pd.date_range("2025-01-03", periods=60, freq="W-FRI")
    factor = pd.Series([((i * 7) % 11 - 5) / 100 for i in range(60)], index=index)
    result = exposure.sensitivity(factor * 2, factor, "pct")
    assert result["beta"] == 2.0 and result["clear"]
    assert not exposure.sensitivity(factor[:10], factor[:10], "pct")["clear"]


def test_revenue_exposure_needs_a_source(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    exposure.save_revenue_exposure("INFY.NS", "geography", "North America", 60, "Annual report p. 1")
    with pytest.raises(ValueError):
        exposure.save_revenue_exposure("INFY.NS", "geography", "Europe", 20, " ")
    result = exposure.user_exposures({"INFY.NS": 0.5, "TCS.NS": 0.5})
    assert result["exposures"][0]["portfolio_share_pct"] == 30.0
    assert result["portfolio_covered_pct"] == {"geography": 50.0}
