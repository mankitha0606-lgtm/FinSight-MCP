import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import regime_server as r
from test_forecast import garch_returns, prices_from


def test_labels_split_the_period_into_quarters():
    vol = pd.Series(np.arange(1.0, 101.0), index=[str(i) for i in range(100)])
    labels, low, high = r.label_regimes(vol)
    counts = labels.value_counts()
    assert counts["calm"] == 25 and counts["turbulent"] == 25 and counts["normal"] == 50
    assert low < high


def test_run_length_counts_the_current_streak():
    assert r.run_length(pd.Series(["calm", "normal", "normal", "normal"])) == 3
    assert r.run_length(pd.Series(["calm"])) == 1


def test_each_day_is_paired_with_the_previous_days_label():
    labels = pd.Series(["calm", "calm", "turbulent"], index=["d1", "d2", "d3"])
    returns = pd.Series([0.1, 0.2, -5.0], index=["d1", "d2", "d3"])
    joined = r.with_previous_label(returns, labels)
    assert list(joined.index) == ["d2", "d3"]
    assert list(joined["regime"]) == ["calm", "calm"]    # the big fall on d3 is NOT counted as turbulent


def test_a_wild_end_of_period_is_turbulent(monkeypatch):
    returns = garch_returns(1400)
    returns.iloc[-40:] = np.tile([0.04, -0.04], 20)    # the last 40 days are very wild
    monkeypatch.setattr(r, "fetch_prices", lambda t, p: prices_from(returns))
    result = r.current_regime("^nsei")
    assert result["regime"] == "turbulent" and result["rolling_21d_vol_pct"] >= result["turbulent_above_pct"]
    assert "not the next ones" in result["summary_text"]


def test_portfolio_by_regime(monkeypatch):
    prices = {"A": prices_from(garch_returns(1400, seed=1)), "B": prices_from(garch_returns(1400, seed=2))}
    monkeypatch.setattr(r, "load_all", lambda period: ({"A": 0.5, "B": 0.5}, prices))
    monkeypatch.setattr(r, "fetch_prices", lambda t, p: prices_from(garch_returns(1400, seed=3)))
    result = r.portfolio_by_regime()
    assert set(result["regimes"]) == {"calm", "normal", "turbulent"}
    assert sum(x["days"] for x in result["regimes"].values()) == result["days_used"]
    assert len(result["summary_lines"]) == 3