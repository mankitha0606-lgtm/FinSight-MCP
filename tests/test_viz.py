import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import viz


def test_known_results_are_drawn_and_bad_ones_do_not_crash():
    risk = {"total_return_pct": -2.0, "annual_volatility_pct": 20.0, "var_95_1day_pct": 2.0,
            "days_used": 240, "last_date": "2026-12-24"}
    results = [("portfolio_get_allocation", {}, json.dumps({"A": 60.0, "B": 40.0})),
               ("portfolio_get_risk", {}, json.dumps(risk)),
               ("portfolio_get_risk", {}, "not json"),
               ("news_get_news", {}, "{}")]
    assert viz.show_results(results, "t") == ["portfolio_get_allocation", "portfolio_get_risk"]
    viz.evidence(results)
