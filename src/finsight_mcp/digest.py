"""Portfolio digest, written without a language model: every line comes straight from code.

    uv run python src/finsight_mcp/digest.py

Writes digests/digest_<date>.md at the project root and prints it. Schedule it with the
operating system (see README), not with the agent.
"""
from datetime import date
from pathlib import Path

from market_server import fetch_prices
from portfolio_server import load_holdings

OUT = Path(__file__).resolve().parent.parent.parent / "digests"
ALERT_PCT, RECENT_DAYS = 3.0, 5


def closed(prices: dict) -> dict:
    """Completed trading days only (today's session may be unfinished)."""
    return {d: p for d, p in sorted(prices.items()) if d < str(date.today())}


def pct(old: float, new: float) -> float:
    return round((new - old) / old * 100, 2)


def portfolio_values(holdings: dict, prices: dict) -> dict:
    days = sorted(set.intersection(*[set(p) for p in prices.values()]))
    return {d: round(sum(holdings[t] * prices[t][d] for t in holdings), 2) for d in days}


def mover_alerts(prices: dict, days: list, threshold: float) -> list:
    """Days among the given ones on which a holding moved by at least the threshold."""
    found = []
    for ticker, series in prices.items():
        for previous, day in zip(days, days[1:]):
            change = pct(series[previous], series[day])
            if abs(change) >= threshold:
                found.append((day, ticker, change))
    return sorted(found, reverse=True)


def attempt(function):
    """Run an optional section; a failure becomes a note, so one failure does not stop the digest."""
    try:
        return function()
    except Exception as exc:
        return f"{type(exc).__name__}: {exc}"


def build_digest(holdings: dict, prices: dict, market: dict, regime=None, forecast=None) -> str:
    values = portfolio_values(holdings, prices)
    days = sorted(values)
    last, previous = days[-1], days[-2]
    lines = [f"# FinSight digest: {last}", "",
             f"As of the last completed trading day, {last}. Educational only, not financial advice.", "",
             "## Portfolio",
             f"- Value: Rs {values[last]:,.0f}; change on the day Rs {values[last] - values[previous]:,.0f} "
             f"({pct(values[previous], values[last])}%)."]
    if len(days) >= 6:
        lines.append(f"- Over the last 5 trading days: {pct(values[days[-6]], values[last])}%.")
    lines.append(f"- Compared with its highest value in the period: {pct(max(values.values()), values[last])}%. "
                 "Values use today's holdings throughout.")
    for ticker in holdings:
        lines.append(f"- {ticker}: {pct(prices[ticker][previous], prices[ticker][last])}% on the day.")
    lines += ["", "## Market"]
    if last in market and previous in market:
        lines.append(f"- Nifty 50: {pct(market[previous], market[last])}% on the day"
                     + (f", {pct(market[days[-6]], market[last])}% over 5 trading days."
                        if len(days) >= 6 and days[-6] in market else "."))
    else:
        lines.append("- Nifty 50 data was not available for these days.")
    alerts = mover_alerts(prices, days[-(RECENT_DAYS + 1):], ALERT_PCT)
    lines += ["", f"## Alerts (a holding moving {ALERT_PCT:g}% or more in a day, last {RECENT_DAYS} trading days)"]
    lines += [f"- {t} moved {c}% on {d}." for d, t, c in alerts] or ["- None."]
    lines += ["", "## Market regime", regime["summary_text"] if isinstance(regime, dict)
              else f"- Not available: {regime}"]
    lines += ["", "## Volatility outlook", forecast["summary_text"] if isinstance(forecast, dict)
              else f"- Not available: {forecast}"]
    return "\n".join(lines) + "\n"


def main():
    holdings = load_holdings()
    prices = {t: closed(fetch_prices(t, "1y")) for t in holdings}
    market = closed(fetch_prices("^NSEI", "1y"))

    def regime():
        from regime_server import current_regime
        return current_regime()

    def forecast():
        from forecast_server import forecast_volatility
        return forecast_volatility("PORTFOLIO", 5)

    text = build_digest(holdings, prices, market, attempt(regime), attempt(forecast))
    OUT.mkdir(exist_ok=True)
    path = OUT / f"digest_{text.splitlines()[0].split(': ')[1]}.md"
    path.write_text(text, encoding="utf-8")
    print(text)
    print("Saved to", path)


if __name__ == "__main__":
    main()