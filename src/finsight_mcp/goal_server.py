"""MCP server: how likely is a savings goal? A simulation under assumptions YOU supply."""
import numpy as np
from fastmcp import FastMCP

mcp = FastMCP("goal")
SIMULATIONS, SEED = 10_000, 42  # fixed seed: the same inputs always give the same answer


def expected_month_rate(expected_return_pct: float) -> float:
    return (1 + expected_return_pct / 100) ** (1 / 12) - 1


def future_value(monthly_sip: float, years: int, initial: float, expected_return_pct: float) -> float:
    """Value at a steady return, with each month's payment made at the start of the month."""
    m, n = expected_month_rate(expected_return_pct), years * 12
    if m == 0:
        return initial + monthly_sip * n
    return initial * (1 + m) ** n + monthly_sip * (1 + m) * ((1 + m) ** n - 1) / m


def sip_needed(target: float, years: int, initial: float, expected_return_pct: float) -> float:
    """Monthly amount that reaches the target at a steady return (0 if the lump sum is enough)."""
    gap = target - future_value(0, years, initial, expected_return_pct)
    if gap <= 0:
        return 0.0
    return gap / (future_value(1, years, 0, expected_return_pct))


def simulate(monthly_sip, years, initial, expected_return_pct, volatility_pct,
             sims=SIMULATIONS, seed=SEED) -> np.ndarray:
    n = years * 12
    m = expected_month_rate(expected_return_pct)
    sigma = volatility_pct / 100 / np.sqrt(12)
    mu = np.log1p(m) - sigma ** 2 / 2          # so that the average monthly growth equals 1 + m
    growth = np.exp(mu + sigma * np.random.default_rng(seed).standard_normal((sims, n)))
    value = np.full(sims, float(initial))
    for k in range(n):
        value = (value + monthly_sip) * growth[:, k]
    return value


@mcp.tool
def plan_goal(target_amount: float, years: int, monthly_sip: float, initial_amount: float = 0,
              expected_return_pct: float = 10, volatility_pct: float = 15) -> dict:
    """Chance of reaching a target with a monthly investment, under the stated return and volatility."""
    if target_amount <= 0 or not 1 <= years <= 40:
        raise ValueError("target_amount must be above 0 and years between 1 and 40")
    if monthly_sip < 0 or initial_amount < 0 or monthly_sip + initial_amount == 0:
        raise ValueError("Give a monthly_sip or an initial_amount above 0")
    if not -5 <= expected_return_pct <= 25 or not 0 <= volatility_pct <= 50:
        raise ValueError("expected_return_pct must be -5 to 25 and volatility_pct 0 to 50")
    final = simulate(monthly_sip, years, initial_amount, expected_return_pct, volatility_pct)
    p10, p50, p90 = (round(float(np.percentile(final, q))) for q in (10, 50, 90))
    chance = round(float((final >= target_amount).mean()) * 100, 1)
    invested = initial_amount + monthly_sip * years * 12
    return {
        "target_amount": target_amount, "years": years, "monthly_sip": monthly_sip,
        "initial_amount": initial_amount, "total_invested": round(invested, 2),
        "assumed_return_pct": expected_return_pct, "assumed_volatility_pct": volatility_pct,
        "simulations": SIMULATIONS, "chance_of_reaching_target_pct": chance,
        "outcome_p10": p10, "outcome_median": p50, "outcome_p90": p90,
        "value_at_steady_return": round(future_value(monthly_sip, years, initial_amount, expected_return_pct)),
        "sip_needed_at_steady_return": round(sip_needed(target_amount, years, initial_amount, expected_return_pct), 2),
        "summary_text": (f"With Rs {monthly_sip:,.0f} a month for {years} years, assuming {expected_return_pct}% "
                         f"a year with {volatility_pct}% volatility, {chance}% of {SIMULATIONS:,} simulated "
                         f"outcomes reached Rs {target_amount:,.0f}. The median outcome was Rs {p50:,.0f}; "
                         f"1 in 10 ended below Rs {p10:,.0f} and 1 in 10 above Rs {p90:,.0f}. "
                         "This is a simulation under assumptions, not a prediction."),
        "meaning": "The return and volatility are assumptions you chose, not forecasts. Real markets "
                   "can do worse. Amounts are nominal rupees, with no inflation, tax or fees.",
    }


if __name__ == "__main__":
    mcp.run()