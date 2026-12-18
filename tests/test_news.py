import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

from news_server import is_recent, mentions_company, score_titles, summarize


def fake_classifier(titles):
    return [[{"label": "positive", "score": 0.7}, {"label": "negative", "score": 0.1},
             {"label": "neutral", "score": 0.2}] for _ in titles]


def test_scores_use_the_highest_probability():
    row = score_titles(["Profit rises"], fake_classifier)[0]
    assert row["sentiment"] == "positive"
    assert row["net_score"] == 0.6


def test_summary_counts():
    rows = score_titles(["a", "b"], fake_classifier)
    assert summarize(rows) == {"count": 2, "positive": 2, "negative": 0,
                               "neutral": 0, "average_net_score": 0.6}
    assert summarize([]) == {"count": 0}


def test_old_or_undated_headlines_are_dropped():
    now = datetime.now(timezone.utc)
    assert is_recent((now - timedelta(days=2)).isoformat(), 7)
    assert not is_recent((now - timedelta(days=9)).isoformat(), 7)
    assert not is_recent(None, 7)


def test_only_headlines_naming_the_company_are_kept():
    assert mentions_company("Infosys and TITAN sign AI deal", "INFY.NS")
    assert mentions_company("Is TCS a buy?", "TCS.NS")
    assert not mentions_company("Asian Equities Edge Higher", "INFY.NS")
    assert not mentions_company("Microsoft visa limits", "INFY.NS")