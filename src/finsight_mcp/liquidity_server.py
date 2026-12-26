"""MCP server: how hard would it be to sell each holding?

Volume comes from a year of daily history. Yahoo has no market depth and its bid and ask are
often empty or crossed, so a spread is used only when it makes sense and is otherwise assumed.
"""
from datetime import date

import pandas as pd
import yfinance as yf
from fastmcp import FastMCP

from fundamentals import now_text
from market_server import cache
from portfolio_server import load_holdings

mcp = FastMCP("liquidity")
ASSUMED_SPREAD_PCT = 0.10
STRESS_SPREAD_MULTIPLE = 3
MINIMUM_DAYS = 60


@cache.memoize(expire=3600)
def fetch_trading(ticker: str) -> dict:
    stock = yf.Ticker(ticker)
    data = stock.history(period="1y")
    if data.empty:
        raise ValueError(f"No trading data for {ticker}. Indian stocks need .NS or .BO")
    data = data[[day.date() < date.today() for day in data.index]].dropna(subset=["Close", "Volume"])
    data = data[data["Volume"] > 0]
    info = stock.info or {}
    return {"closes": [float(v) for v in data["Close"]], "volumes": [float(v) for v in data["Volume"]],
            "last_date": str(data.index[-1].date()) if len(data) else None,
            "bid": info.get("bid"), "ask": info.get("ask")}


def quoted_spread(bid, ask):
    """Spread in percent, or None when the quote is empty, crossed or implausibly wide."""
    if not bid or not ask or not 0 < bid < ask:
        return None
    spread = (ask - bid) / ((ask + bid) / 2) * 100
    return round(spread, 3) if spread < 5 else None


def slippage(quantity: float, volume: float, daily_volatility: float, spread_pct: float) -> float:
    """Half the spread plus the square-root price impact rule of thumb, in percent."""
    return spread_pct / 2 + daily_volatility * (quantity / volume) ** 0.5 * 100


def assess(closes: list, volumes: list, quantity: float, participation: float, spread_pct: float) -> dict:
    """participation is the fraction of a day's volume you are willing to be."""
    if len(closes) < MINIMUM_DAYS:
        raise ValueError(f"Need at least {MINIMUM_DAYS} trading days")
    volume = pd.Series(volumes)
    returns = pd.Series(closes).pct_change().dropna()
    normal_volume, stressed_volume = float(volume.tail(20).mean()), float(volume.quantile(0.10))
    normal_volatility = float(returns.tail(60).std())
    stressed_volatility = float(returns.rolling(20).std().max())
    value = quantity * closes[-1]

    def case(traded, volatility, spread):
        cost = slippage(quantity, traded, volatility, spread)
        return {"daily_volume": round(traded), "position_pct_of_volume": round(quantity / traded * 100, 4),
                "days_to_sell": round(quantity / (participation * traded), 3),
                "slippage_pct": round(cost, 3), "slippage_cost": round(value * cost / 100, 2)}

    normal = case(normal_volume, normal_volatility, spread_pct)
    stressed = case(min(stressed_volume, normal_volume), max(stressed_volatility, normal_volatility),
                    spread_pct * STRESS_SPREAD_MULTIPLE)
    if stressed["days_to_sell"] > 5 or stressed["slippage_pct"] > 3:
        level = "high"
    elif stressed["days_to_sell"] > 1 or stressed["slippage_pct"] > 1:
        level = "medium"
    else:
        level = "low"
    return {"position_value": round(value, 2), "normal": normal, "stressed": stressed, "risk": level}


@mcp.tool
def analyze_liquidity(participation_pct: float = 10, quantities: dict | None = None) -> dict:
    """Days to sell and likely slippage for each holding, in normal and stressed markets.
    quantities optionally tries a different number of shares, e.g. {"INFY.NS": 500000}."""
    if not 1 <= participation_pct <= 50:
        raise ValueError("participation_pct must be between 1 and 50")
    holdings = load_holdings()
    for ticker, quantity in (quantities or {}).items():
        if not 0 < float(quantity) <= 1e12:
            raise ValueError("Quantities must be above zero")
        holdings[ticker.strip().upper()] = float(quantity)

    rows, problems = [], []
    for ticker, quantity in holdings.items():
        try:
            data = fetch_trading(ticker)
            spread = quoted_spread(data["bid"], data["ask"])
            result = assess(data["closes"], data["volumes"], quantity, participation_pct / 100,
                            ASSUMED_SPREAD_PCT if spread is None else spread)
        except Exception as exc:
            problems.append(f"{ticker}: {exc}")
            continue
        rows.append({"ticker": ticker, "quantity": quantity, "data_to": data["last_date"],
                     "spread_pct": ASSUMED_SPREAD_PCT if spread is None else spread,
                     "spread_source": "assumed" if spread is None else "Yahoo quote", **result})
    hard = [r["ticker"] for r in rows if r["risk"] != "low"]
    return {"holdings": rows, "problems": problems, "participation_pct": participation_pct,
            "calculated_at": now_text(),
            "summary_text": (f"Harder to sell in stressed conditions: {', '.join(hard)}." if hard else
                             f"All {len(rows)} assessed holdings look easy to sell."),
            "meaning": "Estimates, not quotes. Normal uses the 20-day average volume. Stressed uses the "
                       "volume exceeded on 90% of days in the past year, the most volatile 20-day stretch "
                       f"and {STRESS_SPREAD_MULTIPLE} times the spread. Market depth is not available. "
                       "A real crisis can be worse. Source: Yahoo Finance (unofficial)."}


if __name__ == "__main__":
    mcp.run()
