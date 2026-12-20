import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import analytics_server
import portfolio_server


def fake_prices(seed):
    days = [str(date(2025, 1, 1) + timedelta(days=i)) for i in range(80)]
    walk = 100 * np.cumprod(1 + np.random.default_rng(seed).normal(0, 0.01, 80))
    return dict(zip(days, walk.tolist()))


def test_risk_summary_says_it_is_not_a_forecast():
    returns = pd.Series(np.random.default_rng(1).normal(0, 0.01, 40),
                        index=[str(date(2025, 1, 1) + timedelta(days=i)) for i in range(40)])
    text = analytics_server.risk_numbers(returns)["summary_text"]
    assert text.startswith("Over 40 days to ") and "about 5% of days" in text and "not a forecast" in text


def test_driver_lines_rank_by_weight_and_by_risk(monkeypatch):
    weights = {"A": 0.5, "B": 0.3, "C": 0.2}
    prices = {t: fake_prices(i) for i, t in enumerate(weights)}
    monkeypatch.setattr(portfolio_server, "load_all", lambda period: (weights, prices))
    lines = portfolio_server.get_risk_drivers()["summary_lines"]
    assert len(lines) == 3
    assert "A: weight 50.00% (rank 1 of 3 by weight)" in " ".join(lines)
    assert "C: weight 20.00% (rank 3 of 3 by weight)" in " ".join(lines)


def test_stress_summary_lists_every_beta(monkeypatch):
    weights = {"A": 0.5, "B": 0.5}
    prices = {"A": fake_prices(1), "B": fake_prices(2)}
    monkeypatch.setattr(portfolio_server, "load_all", lambda period: (weights, dict(prices)))
    monkeypatch.setattr(portfolio_server, "fetch_prices", lambda t, p: fake_prices(3))
    text = portfolio_server.stress_test(10)["summary_text"]
    assert text.startswith("A 10% fall in the Nifty 50") and "A " in text and "B " in text
    assert "beta above 1" in text