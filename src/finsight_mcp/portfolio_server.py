"""MCP server: analyses the holdings in portfolio.csv."""
import csv
from datetime import date
from pathlib import Path

import pandas as pd
from fastmcp import FastMCP

from analytics_server import daily_returns, risk_numbers
from market_server import fetch_prices

mcp = FastMCP("portfolio")
CSV_FILE = Path(__file__).parent / "portfolio.csv"


def load_holdings() -> dict:
    holdings = {}
    with CSV_FILE.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            ticker, quantity = row["ticker"].strip().upper(), float(row["quantity"])
            if quantity <= 0:
                raise ValueError(f"Quantity for {ticker} must be above zero")
            holdings[ticker] = holdings.get(ticker, 0) + quantity
    if not holdings:
        raise ValueError("portfolio.csv has no holdings")
    return holdings


def weights_from(holdings: dict, prices: dict) -> dict:
    """Each stock's share of the portfolio, using its last completed close."""
    values = {}
    for ticker, quantity in holdings.items():
        closed = [day for day in prices[ticker] if day < str(date.today())]
        values[ticker] = quantity * prices[ticker][max(closed)]
    total = sum(values.values())
    return {ticker: value / total for ticker, value in values.items()}


def load_all(period: str):
    holdings = load_holdings()
    prices = {ticker: fetch_prices(ticker, period) for ticker in holdings}
    return weights_from(holdings, prices), prices


@mcp.tool
def get_allocation() -> dict:
    """Share (%) of each stock in the user's own portfolio."""
    weights, _ = load_all("1mo")
    return {ticker: round(weight * 100, 2) for ticker, weight in weights.items()}


@mcp.tool
def get_risk(period: str = "1y") -> dict:
    """Return, volatility and VaR of the user's WHOLE portfolio (not one stock)."""
    weights, prices = load_all(period)
    table = pd.DataFrame({t: daily_returns(p) for t, p in prices.items()}).dropna()
    result = risk_numbers((table * pd.Series(weights)).sum(axis=1))
    result["assumption"] = "Uses today's allocation for the whole period."
    return result


if __name__ == "__main__":
    mcp.run()