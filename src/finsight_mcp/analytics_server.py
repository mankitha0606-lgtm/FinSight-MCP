"""MCP server: all the math. The LLM never calculates."""
from datetime import date

import pandas as pd
from fastmcp import FastMCP

from market_server import fetch_prices  # reuses the same cache

mcp = FastMCP("analytics")


def daily_returns(prices: dict) -> pd.Series:
    """Percentage change from one day to the next. Today is skipped (market may be open)."""
    closed = {day: price for day, price in prices.items() if day < str(date.today())}
    return pd.Series(closed).sort_index().pct_change().dropna()


def risk_numbers(returns: pd.Series) -> dict:
    if len(returns) < 20:
        raise ValueError("Need at least 20 daily returns. Use a longer period.")
    return {
        "total_return_pct": round(float((1 + returns).cumprod().iloc[-1] - 1) * 100, 2),
        "annual_volatility_pct": round(float(returns.std() * 252 ** 0.5) * 100, 2),
        "var_95_1day_pct": round(max(0.0, float(-returns.quantile(0.05))) * 100, 2),
        "days_used": len(returns),
        "last_date": returns.index[-1],
        "summary_text": (f"Over {len(returns)} days to {returns.index[-1]}: total return "
                         f"{round(float((1 + returns).cumprod().iloc[-1] - 1) * 100, 2)}%, annual volatility "
                         f"{round(float(returns.std() * 252 ** 0.5) * 100, 2)}%, and the one-day loss was worse "
                         f"than {round(max(0.0, float(-returns.quantile(0.05))) * 100, 2)}% on about 5% of days. "
                         "This describes the past, not a forecast."),
        "volatility_meaning": "Standard deviation of daily returns scaled to one year. "
                "Higher means bigger price swings. It is not a daily move.",
        "var_meaning": "Across all days_used, the one-day loss was worse than "
                       "var_95_1day_pct on about 5% of days. Not a maximum or forecast.",
        "return_meaning": "Price change over the period. No benchmark comparison was made.",
    }


@mcp.tool
def get_risk(ticker: str, period: str = "1y") -> dict:
    """Return, annual volatility and 1-day 95% historical VaR for one stock."""
    return risk_numbers(daily_returns(fetch_prices(ticker.upper(), period)))


@mcp.tool
def get_correlation(tickers: list[str], period: str = "1y") -> dict:
    """How closely stocks move together (-1 to 1). Needs at least two tickers."""
    if len(tickers) < 2:
        raise ValueError("Give at least two tickers")
    table = pd.DataFrame({t.upper(): daily_returns(fetch_prices(t.upper(), period)) for t in tickers})
    return table.dropna().corr().round(2).to_dict()


if __name__ == "__main__":
    mcp.run()