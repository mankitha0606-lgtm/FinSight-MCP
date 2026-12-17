import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import portfolio_server


def test_duplicate_rows_are_added(tmp_path, monkeypatch):
    file = tmp_path / "p.csv"
    file.write_text("ticker,quantity\ninfy.ns,2\nINFY.NS,3\n")
    monkeypatch.setattr(portfolio_server, "CSV_FILE", file)
    assert portfolio_server.load_holdings() == {"INFY.NS": 5}


def test_weights_use_value_not_quantity():
    prices = {"A": {"2020-01-01": 100.0}, "B": {"2020-01-01": 300.0}}
    weights = portfolio_server.weights_from({"A": 3, "B": 1}, prices)
    assert weights == {"A": 0.5, "B": 0.5}