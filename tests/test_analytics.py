import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

from analytics_server import daily_returns, risk_numbers


def test_daily_returns():
    returns = daily_returns({"2020-01-01": 100, "2020-01-02": 110, "2020-01-03": 99})
    assert returns.round(2).tolist() == [0.10, -0.10]


def test_flat_prices_have_no_risk():
    result = risk_numbers(pd.Series([0.0] * 30, index=[str(i) for i in range(30)]))
    assert result["annual_volatility_pct"] == 0
    assert result["var_95_1day_pct"] == 0


def test_too_little_data():
    with pytest.raises(ValueError):
        risk_numbers(pd.Series([0.01] * 5))