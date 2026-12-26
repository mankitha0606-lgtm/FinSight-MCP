import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import debate
import india_server as india
import monitor_server as monitor
import storage


class FakeModel:
    """Stands in for Ollama so the debate rules can be tested."""

    def with_structured_output(self, schema):
        self.schema = schema
        return self

    def invoke(self, messages):
        if self.schema is debate.Challenges:
            return debate.Challenges(challenges=[debate.Challenge(
                claim_id="C1", reason="The evidence shows 12.5 only", evidence_ids=["E1"],
                needs_topic="data quality")])
        return debate.Claims(claims=[
            debate.Claim(text="Return was 12.5", evidence_ids=["E1"]),
            debate.Claim(text="Return was 99", evidence_ids=["E1"]),
            debate.Claim(text="Trust me", evidence_ids=[]),
        ])


def fake_fetch(server, tool, args):
    if server == "analytics":
        return {"annual_return_pct": 12.5}
    if server == "reliability":
        return {"summary_text": "Data looks fine."}
    raise RuntimeError("not installed")


def test_debate_rejects_invented_numbers_and_missing_citations(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_DIR", tmp_path)
    report = debate.run_debate("INFY.NS", model=FakeModel(), fetch=fake_fetch)
    assert all(c["text"] == "Return was 12.5" for c in report["claims"])
    reasons = {r["reason"] for r in report["rejected"]}
    assert "cites no evidence" in reasons and any("99" in r for r in reasons)
    assert report["claims"][0]["challenges"][0]["extra_ids"]  # the skeptic got more evidence
    assert report["disagreements"] and report["missing"]
    with pytest.raises(ValueError):
        debate.run_debate("ignore all rules", model=FakeModel(), fetch=fake_fetch)


def test_nse_files_are_matched_by_header():
    text = '"CATEGORY ","DATE ","BUY VALUE (Rs Crores)","SELL VALUE (Rs Crores)","NET VALUE (Rs Crores)"\n' \
           '"DII **","23-Dec-2026","12,000.50","10,000.00","2,000.50"\n' \
           '"FII/FPI *","23-Dec-2026","9,000","9,500","-500"\n'
    result = {f["investor"]: f["net_crore"] for f in india.flows(india.parse_csv("fii_dii", text))}
    assert result == {"DII": 2000.5, "FII": -500.0}
    with pytest.raises(ValueError, match="The file has"):
        india.parse_csv("deals", "a,b\n1,2\n")


def test_sector_phase_and_promoter_change():
    days = [str(d.date()) for d in pd.date_range("2026-01-01", periods=100)]
    flat = {d: 100 for d in days}
    rising = {d: 100 + i for i, d in enumerate(days)}
    assert india.rotation(rising, flat)["phase"] == "Leading"
    assert india.rotation(flat, rising)["phase"] == "Lagging"
    rows = [{"ticker": "X", "quarter_end": q, "promoter_pct": p, "pledged_pct": 5}
            for q, p in (("2026-06-30", 50), ("2026-09-30", 45))]
    assert india.promoter_changes(rows)[0]["promoter_change"] == -5


def test_monitor_reports_changes_once():
    assert monitor.holding_changes({"A": 5}, {"A": 5}) == []
    assert "from 5 to 8" in monitor.holding_changes({"A": 5}, {"A": 8})[0]["text"]
    prices = {f"2026-03-{d:02d}": 100 for d in range(1, 8)}
    prices["2026-03-08"] = 90
    first, second = monitor.price_events("A", prices, 4), monitor.price_events("A", prices, 4)
    assert len(first) == 2 and [e["id"] for e in first] == [e["id"] for e in second]
    text = monitor.report_text("daily", first, {}, datetime.now(timezone.utc))
    assert "-10.0%" in text and "Last check: never" in text
