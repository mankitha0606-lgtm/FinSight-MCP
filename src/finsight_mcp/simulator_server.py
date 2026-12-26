"""MCP server: what might a hypothetical event do to the portfolio?

Each stock's weekly moves are regressed on the factors a scenario changes (about 2 years).
The estimate is that fitted sensitivity times the size of the change. It is not a forecast.
"""
import math

import numpy as np
import pandas as pd
from fastmcp import FastMCP

from exposure_server import FACTORS, weekly_changes
from fundamentals import now_text
from market_server import fetch_prices
from portfolio_server import load_all

mcp = FastMCP("simulator")
SHOCKS = {  # input name: (factor in FACTORS, smallest allowed, largest allowed)
    "nifty_pct": ("Nifty 50 market", -50, 50),
    "usd_inr_pct": ("US dollar in rupees", -30, 30),
    "oil_pct": ("Brent crude oil", -70, 100),
    "us10y_points": ("US 10-year yield", -3, 3),
}
MINIMUM_WEEKS = 60
SCENARIOS = [
    {"name": "Crude oil up 20%", "shocks": {"oil_pct": 20}, "basis": "The event itself"},
    {"name": "Rupee weakens 5%", "shocks": {"usd_inr_pct": 5}, "basis": "The event itself"},
    {"name": "US 10-year yield up 1 point", "shocks": {"us10y_points": 1}, "basis": "The event itself"},
    {"name": "Indian market falls 10%", "shocks": {"nifty_pct": -10}, "basis": "The event itself"},
    {"name": "RBI raises interest rates", "shocks": {"nifty_pct": -3, "usd_inr_pct": -1},
     "basis": "Assumed translation: no RBI rate series is used"},
    {"name": "Inflation surprise", "shocks": {"nifty_pct": -5, "usd_inr_pct": 2, "oil_pct": 10, "us10y_points": 0.5},
     "basis": "Assumed translation: no inflation series is used"},
    {"name": "US recession", "shocks": {"nifty_pct": -12, "usd_inr_pct": 5, "oil_pct": -25, "us10y_points": -1},
     "basis": "Assumed translation: no recession data is used"},
]


def clean_shocks(shocks: dict) -> dict:
    unknown = set(shocks) - set(SHOCKS)
    if unknown:
        raise ValueError(f"Unknown inputs: {', '.join(sorted(unknown))}. Use: {', '.join(SHOCKS)}")
    cleaned = {}
    for key, value in shocks.items():
        value = float(value)
        _, low, high = SHOCKS[key]
        if not low <= value <= high:  # also rejects nan
            raise ValueError(f"{key} must be between {low} and {high}")
        if value:
            cleaned[key] = value
    if not cleaned:
        raise ValueError("Change at least one factor")
    return cleaned


def estimate(stock: pd.Series, factors: pd.DataFrame, moves: list) -> dict:
    """Least-squares fit of stock on factors, then apply moves. Range is about 2 standard errors."""
    table = pd.concat([stock.rename("stock"), factors], axis=1, join="inner").dropna()
    n = len(table)
    if n < MINIMUM_WEEKS:
        return {"impact_pct": None, "low_pct": None, "high_pct": None, "weeks": n, "r_squared": None}
    y = table["stock"].to_numpy()
    x = np.column_stack([np.ones(n), table[factors.columns].to_numpy()])
    coefficients = np.linalg.lstsq(x, y, rcond=None)[0]
    residual = y - x @ coefficients
    covariance = np.linalg.pinv(x.T @ x) * (residual @ residual) / (n - x.shape[1])
    point = np.array([0.0, *moves])
    move = float(point @ coefficients)
    error = math.sqrt(max(float(point @ covariance @ point), 0))
    total = float(((y - y.mean()) ** 2).sum())
    return {"impact_pct": round(move * 100, 2),
            "low_pct": round((move - 2 * error) * 100, 2),
            "high_pct": round((move + 2 * error) * 100, 2),
            "weeks": n,
            "r_squared": round(1 - float(residual @ residual) / total, 2) if total else None}


@mcp.tool
def list_scenarios() -> dict:
    """Ready-made scenarios and the factor changes each one assumes."""
    return {"scenarios": SCENARIOS, "limits": {k: [low, high] for k, (_, low, high) in SHOCKS.items()}}


@mcp.tool
def simulate_events(scenarios: list[dict]) -> dict:
    """Estimate the effect of up to 6 scenarios on the user's portfolio. Each scenario has a name
    and shocks, using nifty_pct, usd_inr_pct, oil_pct or us10y_points, e.g. {"oil_pct": 20}."""
    if not 1 <= len(scenarios) <= 6:
        raise ValueError("Give 1 to 6 scenarios")
    scenarios = [{"name": str(s.get("name", "Scenario"))[:80], "shocks": clean_shocks(s.get("shocks", {}))}
                 for s in scenarios]
    weights, prices = load_all("2y")
    stocks = {t: weekly_changes(p) for t, p in prices.items()}
    stocks["PORTFOLIO"] = (pd.DataFrame(stocks).dropna() * pd.Series(weights)).sum(axis=1)

    history = {}
    for key in {k for s in scenarios for k in s["shocks"]}:
        symbol, kind, _ = FACTORS[SHOCKS[key][0]]
        history[key] = weekly_changes(fetch_prices(symbol, "2y"), kind)

    results = []
    for scenario in scenarios:
        keys = list(scenario["shocks"])
        factors = pd.concat([history[k].rename(k) for k in keys], axis=1, join="inner")
        moves = [scenario["shocks"][k] / (1 if k.endswith("points") else 100) for k in keys]
        rows = {name: estimate(series, factors, moves) for name, series in stocks.items()}
        warnings = []
        for key, move in zip(keys, moves):
            largest = float(factors[key].abs().max())
            if abs(move) > largest:
                warnings.append(f"{SHOCKS[key][0]}: this change is bigger than any single week in the data, "
                                "so the estimate stretches beyond what was observed.")
        portfolio = rows.pop("PORTFOLIO")
        results.append({**scenario, "portfolio": portfolio,
                        "holdings": [{"ticker": t, "weight_pct": round(weights[t] * 100, 2), **r}
                                     for t, r in rows.items()],
                        "warnings": warnings})

    lines = [f"{r['name']}: not enough data" if r["portfolio"]["impact_pct"] is None else
             f"{r['name']}: portfolio {r['portfolio']['impact_pct']:+}% "
             f"(range {r['portfolio']['low_pct']:+}% to {r['portfolio']['high_pct']:+}%)" for r in results]
    return {"results": results, "calculated_at": now_text(), "summary_text": ". ".join(lines) + ".",
            "meaning": "Based on weekly co-movement over about 2 years. The range covers statistical "
                       "uncertainty in the fitted sensitivity only, not everything that could happen. "
                       "A low r_squared means these factors explain little of the stock's moves. "
                       "Correlation is not cause. Source: Yahoo Finance (unofficial). Not advice."}


if __name__ == "__main__":
    mcp.run()
