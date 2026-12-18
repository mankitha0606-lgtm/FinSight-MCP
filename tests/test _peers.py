import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

from peer_server import clean, compare


def test_gap_and_outlier():
    infos = {"A": {"trailingPE": 0, "pe_ratio": 30}, "B": {"pe_ratio": 10},
             "C": {"pe_ratio": 20}, "D": {"pe_ratio": 20}}
    pe = compare("A", infos)["pe_ratio"]
    assert pe["peer_median"] == 20
    assert pe["gap_vs_median_pct"] == 50.0
    assert pe["outlier"] is False


def test_missing_data_is_reported_not_guessed():
    infos = {"A": {"pe_ratio": 30}, "B": {"pe_ratio": None}, "C": {"pe_ratio": 20}}
    assert compare("A", infos)["pe_ratio"]["status"].startswith("unavailable")


def test_percent_fields_are_scaled():
    assert clean("return_on_equity_pct", 0.256) == 25.6
    assert clean("pe_ratio", None) is None