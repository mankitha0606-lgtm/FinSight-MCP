import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import earnings_server as earnings
import investigation_server as investigation
import simulator_server as simulator
import storage

QUARTERS = [{"period_end": "2026-09-30", "revenue": 108.0, "operating_income": 27.0, "net_income": 20.0},
            {"period_end": "2025-09-30", "revenue": 100.0, "operating_income": 22.0, "net_income": 20.0}]


def test_simulation_recovers_a_known_sensitivity():
    index = pd.date_range("2025-01-03", periods=80, freq="W-FRI")
    oil = pd.Series([((i * 7) % 11 - 5) / 100 for i in range(80)], index=index)
    result = simulator.estimate(oil * 0.5, oil.to_frame("oil_pct"), [0.2])
    assert result["impact_pct"] == 10.0 and result["r_squared"] == 1.0
    assert simulator.estimate(oil[:20], oil[:20].to_frame("oil_pct"), [0.2])["impact_pct"] is None


@pytest.mark.parametrize("shocks", [{}, {"gold_pct": 5}, {"oil_pct": 500}, {"oil_pct": float("nan")}])
def test_bad_shocks_are_rejected(shocks):
    with pytest.raises(ValueError):
        simulator.clean_shocks(shocks)


def test_claim_verdicts():
    def verdict(text, statement="INR", today=date(2026, 11, 1)):
        claim = investigation.parse_claim(text)
        return investigation.check_figures(claim, QUARTERS, statement, "INR", today)["verdict"]

    assert verdict("Infosys revenue rose 8% in the quarter") == "matches_reported_figure"
    assert verdict("Infosys revenue fell 8%") == "differs_from_reported_figures"
    assert verdict("Infosys revenue fell 8%", today=date(2027, 6, 1)) == "cannot_confirm"
    assert verdict("Infosys revenue rose 20%", "USD") == "cannot_confirm"
    assert verdict("Infosys revenue may rise 8%") == "not_checkable"
    assert verdict("Infosys shares rose 8%") == "not_checkable"


def test_conflicting_headline_is_flagged():
    claim = investigation.parse_claim("Infosys revenue rose 8%")
    headlines = [{"title": "Infosys revenue grew 3%", "published": "2026-10-02", "link": "", "source": "A"},
                 {"title": "TCS revenue grew 3%", "published": "2026-10-01", "link": "", "source": "B"}]
    related = investigation.related_headlines("Infosys revenue rose 8%", "INFY.NS", claim, headlines)
    assert [h["conflicts"] for h in related] == [True]


def record(**changes):
    return {"ticker": "X", "period_end": "2026-09-30", "metric": "revenue", "value": 100.0,
            "currency": "INR", **changes}


def test_surprise_needs_matching_currency_and_a_result():
    assert earnings.compare(record(), QUARTERS, "INR")["status"] == "positive"
    assert earnings.compare(record(), QUARTERS, "USD")["status"] == "not_comparable"
    assert earnings.compare(record(actual_value=90.0), QUARTERS, "USD")["status"] == "negative"
    assert earnings.compare(record(period_end="2026-12-31"), QUARTERS, "INR")["status"] == "waiting"
    margin = record(metric="operating_margin_pct", value=25.2)
    assert earnings.compare(margin, QUARTERS, "USD")["status"] == "in_line"


def test_guidance_change_is_tracked(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    assert earnings.record_guidance("infy.ns", "fy27", 4, 7, "Q1 release")["change"] == "first entry"
    assert earnings.record_guidance("INFY.NS", "FY27", 3, 5, "Q2 release")["change"] == "lowered"
    with pytest.raises(ValueError):
        earnings.record_guidance("INFY.NS", "FY27", 3, 5, " ")
