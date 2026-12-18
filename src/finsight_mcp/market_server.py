"""MCP server: the tools."""
from pathlib import Path
import time

import yfinance as yf
from diskcache import Cache
from fastmcp import FastMCP

mcp = FastMCP("market-data")
cache = Cache(str(Path(__file__).parent / "cache"))


@cache.memoize(expire=3600)  # caching: reuse the answer for 1 hour
def fetch_prices(ticker: str, period: str) -> dict:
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