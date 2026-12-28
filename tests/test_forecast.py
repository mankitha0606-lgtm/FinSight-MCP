import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import forecast_server as f


def garch_returns(n=1500, seed=0, tail=None):
    """Daily returns (as fractions) from a GARCH(1,1) process, so volatility comes in clusters."""
    rng = np.random.default_rng(seed)
    omega, alpha, beta = 0.05, 0.1, 0.85
    r, v = np.zeros(n), np.full(n, omega / (1 - alpha - beta))
    for t in range(1, n):
        v[t] = omega + alpha * r[t - 1] ** 2 + beta * v[t - 1]
        r[t] = np.sqrt(v[t]) * rng.standard_normal()
    r = r / 100
    if tail is not None:
        r[-10:] = tail
    dates = pd.bdate_range(end="2026-11-30", periods=n).strftime("%Y-%m-%d")
    return pd.Series(r, index=dates)


def prices_from(returns: pd.Series) -> dict:
    return dict(zip(returns.index, (100 * (1 + returns).cumprod()).round(4)))


def test_the_band_is_ordered_and_positive():
    r = f.fit_and_forecast(garch_returns(), 5)
    assert 0 < r["band_p10_pct"] < r["band_median_pct"] < r["band_p90_pct"]
    assert 0.8 < r["persistence"] < 1.0 and r["observations"] == 1500


def test_the_same_data_gives_the_same_forecast():
    assert f.fit_and_forecast(garch_returns(), 5) == f.fit_and_forecast(garch_returns(), 5)


def test_recent_turbulence_raises_the_forecast():
    calm = f.fit_and_forecast(garch_returns(tail=np.tile([0.001, -0.001], 5)), 5)
    wild = f.fit_and_forecast(garch_returns(tail=np.tile([0.04, -0.04], 5)), 5)
    assert wild["forecast_vol_pct"] > calm["forecast_vol_pct"]


def test_too_little_data_is_refused():
    with pytest.raises(ValueError, match="at least"):
        f.fit_and_forecast(garch_returns(300), 5)


def test_the_tool_states_what_it_is(monkeypatch):
    monkeypatch.setattr(f, "fetch_prices", lambda t, p: prices_from(garch_returns()))
    result = f.forecast_volatility("infy.ns", 5)
    assert result["ticker"] == "INFY.NS" and "not which way" in result["summary_text"]
    with pytest.raises(ValueError):
        f.forecast_volatility("INFY.NS", 40)


def test_the_portfolio_option_uses_the_weights(monkeypatch):
    prices = {"A": prices_from(garch_returns(seed=1)), "B": prices_from(garch_returns(seed=2))}
    monkeypatch.setattr(f, "load_all", lambda period: ({"A": 0.6, "B": 0.4}, prices))
    result = f.forecast_volatility("portfolio", 5)
    assert result["ticker"] == "PORTFOLIO" and "the portfolio's" in result["summary_text"]
    assert f.forecast_volatility("", 5) == result  # an empty ticker means the portfolio