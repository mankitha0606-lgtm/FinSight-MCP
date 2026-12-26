"""Company data shared by the reliability, thesis and exposure servers."""
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf

from market_server import cache

PROFILE_FIELDS = [
    "longName", "currency", "financialCurrency", "sector", "industry", "country",
    "currentPrice", "trailingPE", "trailingEps", "returnOnEquity", "debtToEquity",
    "totalRevenue", "mostRecentQuarter",
]
STATEMENT_ROWS = {"revenue": "Total Revenue", "operating_income": "Operating Income",
                  "net_income": "Net Income"}


def now_text() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def number(value):
    """A finite float, or None when the source has no usable value."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if value == value and abs(value) != float("inf") else None


@cache.memoize(expire=3600)
def fetch_profile(ticker: str) -> dict:
    info = yf.Ticker(ticker).info
    if not info or info.get("quoteType") is None:
        raise ValueError(f"No company data for {ticker}. Indian stocks need .NS or .BO")
    return {**{field: info.get(field) for field in PROFILE_FIELDS}, "retrieved_at": now_text()}


@cache.memoize(expire=21600)
def fetch_quarters(ticker: str) -> list:
    """Quarterly income statement, newest quarter first. Missing figures are None."""
    table = yf.Ticker(ticker).quarterly_income_stmt
    if table is None or table.empty:
        return []
    quarters = []
    for column in sorted(table.columns, reverse=True):
        row = {"period_end": str(column.date())}
        for name, label in STATEMENT_ROWS.items():
            row[name] = number(table.at[label, column]) if label in table.index else None
        # NEW: Yahoo sometimes uses a different name for revenue
        if row["revenue"] is None and "Operating Revenue" in table.index:
            row["revenue"] = number(table.at["Operating Revenue", column])
        quarters.append(row)
    return quarters


@cache.memoize(expire=3600)
def fetch_history(ticker: str, period: str) -> list:
    """Raw closes as [date, price or None]. Unlike fetch_prices, gaps are kept."""
    data = yf.Ticker(ticker).history(period=period)
    if data.empty:
        raise ValueError(f"No price history for {ticker}")
    return [[str(day.date()), None if pd.isna(price) else round(float(price), 2)]
            for day, price in data["Close"].items()]
