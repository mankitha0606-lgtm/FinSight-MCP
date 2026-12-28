"""MCP server: the tools."""
from pathlib import Path
import re
import time

import yfinance as yf
from diskcache import Cache
from fastmcp import FastMCP

mcp = FastMCP("market-data")
cache = Cache(str(Path(__file__).parent / "cache"))


def clean_period(period: str) -> str:
    """Models often write '1 year' where Yahoo needs '1y'."""
    text = str(period).lower().replace(" ", "").replace("-", "")
    for word, short in (("months", "mo"), ("month", "mo"), ("years", "y"), ("year", "y"),
                        ("days", "d"), ("day", "d")):
        text = text.replace(word, short)
    if not re.fullmatch(r"\d+(d|wk|mo|y)|ytd|max", text):
        raise ValueError(f"period must look like 5d, 1mo or 1y, not {period!r}")
    return text


@cache.memoize(expire=3600)  # caching: reuse the answer for 1 hour
def fetch_prices(ticker: str, period: str) -> dict:
    period = clean_period(period)
    for attempt in range(3):
        data = yf.Ticker(ticker).history(period=period)
        if not data.empty:
            break
        time.sleep(2)
    if data.empty:
        raise ValueError(f"No data for {ticker}. Indian stocks need .NS or .BO")
    return {str(day.date()): round(float(price), 2) for day, price in data["Close"].dropna().items()}


@mcp.tool
def get_prices(ticker: str, period: str = "1mo") -> dict:
    """Get daily closing prices. ticker e.g. INFY.NS; period e.g. 5d, 1mo, 1y."""
    return fetch_prices(ticker.upper(), period)


if __name__ == "__main__":
    mcp.run()