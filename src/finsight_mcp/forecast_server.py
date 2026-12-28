"""MCP server: a GARCH volatility forecast. It estimates how bumpy prices may be, never which way they go."""
import numpy as np
import pandas as pd
from arch import arch_model
from fastmcp import FastMCP

from analytics_server import daily_returns
from market_server import fetch_prices
from portfolio_server import load_all

mcp = FastMCP("forecast")
SIMULATIONS, SEED, YEAR = 1000, 42, 252
MIN_DAYS = 500   # about two years of daily returns; fewer is too little to fit the model


def annual(daily_pct: float) -> float:
    return float(daily_pct * np.sqrt(YEAR))


def fit_and_forecast(returns: pd.Series, horizon: int) -> dict:
    """Fit a GARCH(1,1) to daily returns and forecast the average volatility over the horizon."""
    if len(returns) < MIN_DAYS:
        raise ValueError(f"Need at least {MIN_DAYS} daily returns; have {len(returns)}.")
    pct = returns * 100
    result = arch_model(pct, mean="Constant", vol="GARCH", p=1, q=1, dist="normal").fit(disp="off")
    if result.convergence_flag != 0:
        raise ValueError("The volatility model did not converge, so no forecast is given.")
    alpha, beta, omega = (float(result.params[k]) for k in ("alpha[1]", "beta[1]", "omega"))
    persistence = alpha + beta
    expected_var = result.forecast(horizon=horizon, reindex=False).variance.values[0]
    seeded = np.random.RandomState(SEED)   # fixed seed: the same data always gives the same band
    paths = result.forecast(horizon=horizon, method="simulation", simulations=SIMULATIONS, reindex=False,
                            rng=lambda size: seeded.standard_normal(size)).simulations.variances[0]
    path_vol = np.sqrt(paths.mean(axis=1)) * np.sqrt(YEAR)
    p10, p50, p90 = (float(x) for x in np.percentile(path_vol, [10, 50, 90]))
    return {
        "observations": int(len(returns)),
        "forecast_vol_pct": round(annual(np.sqrt(expected_var.mean())), 2),
        "band_p10_pct": round(p10, 2), "band_median_pct": round(p50, 2), "band_p90_pct": round(p90, 2),
        "realised_21d_vol_pct": round(annual(float(pct.tail(21).std())), 2),
        "sample_vol_pct": round(annual(float(pct.std())), 2),
        "long_run_model_vol_pct": round(annual(np.sqrt(omega / (1 - persistence))), 2) if persistence < 1 else None,
        "persistence": round(persistence, 3),
    }


@mcp.tool
def forecast_volatility(ticker: str = "PORTFOLIO", horizon_days: int = 5) -> dict:
    """Estimate volatility (price bumpiness) for the next few trading days for a stock, an index
    such as ^NSEI, or the user's portfolio (the default). It does not predict direction."""
    if not 1 <= horizon_days <= 22:
        raise ValueError("horizon_days must be between 1 and 22")
    ticker = ticker.strip().upper() or "PORTFOLIO"  # models sometimes send an empty string
    if ticker == "PORTFOLIO":
        weights, prices = load_all("3y")
        table = pd.DataFrame({t: daily_returns(p) for t, p in prices.items()}).dropna()
        returns = (table * pd.Series(weights)).sum(axis=1)
        label = "the portfolio's"
    else:
        returns = daily_returns(fetch_prices(ticker, "3y"))
        label = f"{ticker}'s"
    r = fit_and_forecast(returns, horizon_days)
    r.update(ticker=ticker, horizon_days=horizon_days)
    r["summary_text"] = (
        f"Over the next {horizon_days} trading days, {label} volatility is estimated at "
        f"{r['forecast_vol_pct']}% a year; the middle 80% of simulated paths ranged from "
        f"{r['band_p10_pct']}% to {r['band_p90_pct']}%. The last 21 days realised {r['realised_21d_vol_pct']}%, "
        f"and the 3-year figure is {r['sample_vol_pct']}%. This estimates how bumpy prices may be, "
        "not which way they will move.")
    r["meaning"] = ("GARCH(1,1) fitted to 3 years of daily returns. Volatility tends to come in clusters, "
                    "which is what the model uses. The band comes from simulated paths of the fitted model "
                    "and does not include uncertainty about the model itself. A portfolio uses today's "
                    "weights throughout.")
    return r


if __name__ == "__main__":
    mcp.run()