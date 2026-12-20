import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import digest as d

HOLDINGS = {"A": 10, "B": 5}
DAYS = ["2020-01-0%d" % i for i in range(1, 8)]
PRICES = {"A": dict(zip(DAYS, [100, 100, 100, 100, 100, 100, 94])),      # a 6% fall on the last day
          "B": dict(zip(DAYS, [200, 201, 202, 203, 204, 205, 206]))}
MARKET = dict(zip(DAYS, [1000, 1001, 1002, 1003, 1004, 1005, 1000]))


def test_values_and_percentages():
    values = d.portfolio_values(HOLDINGS, PRICES)
    assert values["2020-01-01"] == 2000 and values["2020-01-07"] == 10 * 94 + 5 * 206
    assert d.pct(100, 94) == -6.0


def test_big_moves_are_found():
    alerts = d.mover_alerts(PRICES, DAYS, 3.0)
    assert alerts == [("2020-01-07", "A", -6.0)]


def test_digest_text_comes_from_the_numbers():
    text = d.build_digest(HOLDINGS, PRICES, MARKET, regime={"summary_text": "Calm."}, forecast="ValueError: x")
    assert "# FinSight digest: 2020-01-07" in text
    assert "Value: Rs 1,970" in text and "A moved -6.0% on 2020-01-07" in text
    assert "Nifty 50: -0.5%" in text
    assert "Calm." in text and "Not available: ValueError: x" in text


def test_a_failing_section_becomes_a_note():
    assert d.attempt(lambda: 1 / 0).startswith("ZeroDivisionError")
    assert d.attempt(lambda: "fine") == "fine"