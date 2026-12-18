import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

from portfolio_server import beta, contributions


def test_stock_moving_twice_the_market_has_beta_two():
    market = pd.Series([0.01, -0.02, 0.03, 0.00])
    assert beta(market * 2, market) == pytest.approx(2)


def test_risk_shares_add_to_one():
    table = pd.DataFrame({"A": [0.01, -0.02, 0.03], "B": [0.00, 0.01, -0.01]})
    shares = contributions(table, pd.Series({"A": 0.5, "B": 0.5}))
    assert shares.sum() == pytest.approx(1)