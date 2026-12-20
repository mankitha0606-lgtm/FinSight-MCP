"""MCP server: label market conditions as calm, normal or turbulent, from volatility alone."""
import numpy as np
import pandas as pd
from fastmcp import FastMCP

from analytics_server import daily_returns
from market_server import fetch_prices
from portfolio_server import load_all

mcp = FastMCP("regime")
WINDOW, CALM_Q, TURBULENT_Q, YEAR = 21, 0.25, 0.75, 252


def rolling_vol(returns: pd.Series) -> pd.Series:
    """Annualised volatility (in %) over the last 21 days."""
    return (returns.rolling(WINDOW).std() * np.sqrt(YEAR) * 100).dropna()


def label_regimes(vol: pd.Series):
    """Bottom quarter of the period's own volatility is calm, top quarter turbulent."""
    low, high = float(vol.quantile(CALM_Q)), float(vol.quantile(TURBULENT_Q))
    labels = pd.Series(np.where(vol <= low, "calm", np.where(vol >= high, "turbulent", "normal")),
                       index=vol.index)
    return labels, low, high


def with_previous_label(returns: pd.Series, labels: pd.Series) -> pd.DataFrame:
    """Pair each day's return with the regime label of the day BEFORE, which was known when the day began.
    Using the same day would be circular: a turbulent day is partly defined by its own big move."""
    return pd.DataFrame({"ret": returns, "regime": labels.shift(1)}).dropna()


def run_length(labels: pd.Series) -> int:
    count = 0
    for value in reversed(labels.tolist()):
        if value != labels.iloc[-1]:
            break
        count += 1
    return count


@mcp.tool
def current_regime(ticker: str = "^NSEI") -> dict:
    """Is the market (default Nifty 50) calm, normal or turbulent right now, judged by volatility?"""
    ticker = ticker.strip().upper()
    vol = rolling_vol(daily_returns(fetch_prices(ticker, "5y")))
    if len(vol) < 250:
        raise ValueError("Not enough history to label regimes.")
    labels, low, high = label_regimes(vol)
    now, regime, days = round(float(vol.iloc[-1]), 2), labels.iloc[-1], run_length(labels)
    share = {k: round(float((labels == k).mean()) * 100, 1) for k in ("calm", "normal", "turbulent")}
    return {
        "ticker": ticker, "as_of": str(vol.index[-1]), "regime": regime,
        "rolling_21d_vol_pct": now, "calm_below_pct": round(low, 2), "turbulent_above_pct": round(high, 2),
        "days_in_current_regime": days, "share_of_days_pct": share, "history_days": int(len(vol)),
        "summary_text": (f"{ticker} is in a {regime} regime as of {vol.index[-1]}: its 21-day volatility is "
                         f"{now}% a year, against calm at or below {round(low, 2)}% and turbulent at or above "
                         f"{round(high, 2)}% over the last {len(vol)} trading days. It has been in this "
                         f"regime for {days} trading days. This describes the past 21 days, not the next ones."),
        "meaning": "Regimes are defined only by this series' own volatility: the lowest quarter of the "
                   "period is calm and the highest quarter is turbulent. They are descriptions, not forecasts.",
    }


@mcp.tool
def portfolio_by_regime() -> dict:
    """How the user's portfolio behaved on days that followed calm, normal and turbulent market regimes."""
    weights, prices = load_all("5y")
    table = pd.DataFrame({t: daily_returns(p) for t, p in prices.items()}).dropna()
    portfolio = (table * pd.Series(weights)).sum(axis=1) * 100
    labels, _, _ = label_regimes(rolling_vol(daily_returns(fetch_prices("^NSEI", "5y"))))
    joined = with_previous_label(portfolio, labels)
    regimes, lines = {}, []
    for name in ("calm", "normal", "turbulent"):
        part = joined[joined["regime"] == name]["ret"]
        if len(part) < 20:
            continue
        regimes[name] = {"days": int(len(part)), "share_of_days_pct": round(len(part) / len(joined) * 100, 1),
                         "annual_vol_pct": round(float(part.std() * np.sqrt(YEAR)), 2),
                         "average_daily_return_pct": round(float(part.mean()), 3),
                         "worst_day_pct": round(float(part.min()), 2)}
        r = regimes[name]
        lines.append(f"After {name} days ({r['days']} days): annual volatility {r['annual_vol_pct']}%, "
                     f"average daily return {r['average_daily_return_pct']}%, worst day {r['worst_day_pct']}%.")
    return {"regimes": regimes, "summary_lines": lines, "days_used": int(len(joined)),
            "meaning": "Market regimes use the Nifty 50's volatility. The portfolio uses today's weights "
                       "for the whole period. Averages over short samples are noisy, and past behaviour "
                       "does not promise future behaviour."}


if __name__ == "__main__":
    mcp.run()