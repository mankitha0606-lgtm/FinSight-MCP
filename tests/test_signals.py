import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import signals_server as s


def test_too_few_headlines_is_not_judged():
    assert s.assess(2, 0.9, -10)[0] == "insufficient_evidence"


def test_weak_signals_are_not_judged():
    assert s.assess(5, 0.05, -10)[0] == "no_clear_signal"
    assert s.assess(5, 0.6, 1.0)[0] == "no_clear_signal"


def test_agreement_and_disagreement():
    assert s.assess(5, 0.5, 8)[0] == "agree"
    status, text = s.assess(5, 0.5, -8)
    assert status == "disagree"
    assert text == "Headlines lean positive, but the price fell 8%."
    assert s.assess(5, -0.5, 8)[1] == "Headlines lean negative, but the price rose 8%."


def test_tool_end_to_end(monkeypatch):
    today = date.today()
    prices = {str(today - timedelta(days=i)): 75.0 + i for i in range(1, 25)}
    monkeypatch.setattr(s, "closed_prices", lambda t, p: dict(sorted(prices.items())))
    posted = (today - timedelta(days=10)).isoformat() + "T09:00:00Z"
    monkeypatch.setattr(s, "fetch_headlines", lambda t, c: [
        {"title": f"Infosys wins deal {i}", "published": posted, "source": "x", "link": "u"} for i in range(4)])
    monkeypatch.setattr(s, "score_titles", lambda titles: [
        {"sentiment": "positive", "positive": 0.8, "negative": 0.1, "neutral": 0.1, "net_score": 0.7} for _ in titles])
    result = s.compare_news_and_price("infy.ns", 30)
    assert result["status"] == "disagree"   # the price series above falls over time
    assert result["headline_count"] == 4 and result["price_change_pct"] < -3
    assert result["price_start_date"] == str(today - timedelta(days=11))  # the close before the news


def test_days_are_validated():
    with pytest.raises(ValueError):
        s.compare_news_and_price("INFY.NS", 3)