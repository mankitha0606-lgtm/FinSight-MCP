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


def beta(stock: pd.Series, market: pd.Series) -> float:
    """How much a stock has moved, on average, per 1% move in the market."""
    return float(stock.cov(market) / market.var())


def contributions(table: pd.DataFrame, weights: pd.Series) -> pd.Series:
    """Each stock's share of total portfolio variance. The shares add up to 1."""
    portfolio = (table * weights).sum(axis=1)
    return table.apply(lambda stock: stock.cov(portfolio)) * weights / portfolio.var()


@mcp.tool
def stress_test(market_fall_pct: float | str = 10) -> dict:
    """Estimate the loss to the user's portfolio if the Nifty 50 market index falls.
    market_fall_pct is a number of percent, e.g. 10 for a 10% fall."""
    market_fall_pct = float(str(market_fall_pct).strip().rstrip("%"))
    if not 0 < market_fall_pct <= 60:
        raise ValueError("market_fall_pct must be between 0 and 60")
    weights, prices = load_all("1y")
    prices["MARKET"] = fetch_prices("^NSEI", "1y")
    table = pd.DataFrame({t: daily_returns(p) for t, p in prices.items()}).dropna()
    betas = {t: beta(table[t], table["MARKET"]) for t in weights}
    fall = sum(weights[t] * betas[t] for t in weights) * market_fall_pct
    return {
        "market_fall_pct": market_fall_pct,
        "estimated_portfolio_fall_pct": round(fall, 2),
        "beta": {t: round(b, 2) for t, b in betas.items()},
        "summary_text": (f"A {market_fall_pct:g}% fall in the Nifty 50 corresponds to an estimated "
                         f"{round(fall, 2)}% fall in the portfolio. Betas: "
                         + ", ".join(f"{t} {round(b, 2)}" for t, b in betas.items())
                         + ". A beta above 1 means the stock has tended to move more than the market."),
        "meaning": "Rough estimate from 1 year of beta to the Nifty 50. "
                   "Real crashes can be much worse. Not a forecast.",
    }


@mcp.tool
def get_risk_drivers() -> dict:
    """Which stocks in the user's portfolio contribute most to its risk."""
    weights, prices = load_all("1y")
    table = pd.DataFrame({t: daily_returns(p) for t, p in prices.items()}).dropna()
    share = contributions(table, pd.Series(weights)).sort_values(ascending=False)
    by_weight = sorted(weights, key=weights.get, reverse=True)
    lines = [f"{t}: weight {weights[t] * 100:.2f}% (rank {by_weight.index(t) + 1} of {len(by_weight)} by weight), "
             f"risk share {float(share[t]) * 100:.2f}% (rank {list(share.index).index(t) + 1} of {len(share)} by risk share)"
             for t in share.index]
    return {
        "summary_lines": lines,
        "stocks": {t: {"weight_pct": round(weights[t] * 100, 2),
                       "risk_share_pct": round(float(v) * 100, 2)} for t, v in share.items()},
        "meaning": "risk_share_pct is each stock's part of total portfolio variance over 1 year.",
    }


if __name__ == "__main__":
    mcp.run()