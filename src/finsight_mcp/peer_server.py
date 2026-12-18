"""MCP server: compare a company's ratios with its peers."""
from statistics import median

import yfinance as yf
from fastmcp import FastMCP

from market_server import cache  # same disk cache as the price tool

mcp = FastMCP("peers")

# Peers must be chosen by a person, never guessed by the model. Edit freely.
PEER_GROUPS = {
    "IT services": ["INFY.NS", "TCS.NS", "WIPRO.NS", "HCLTECH.NS", "TECHM.NS"],
    "Private banks": ["HDFCBANK.NS", "ICICIBANK.NS", "AXISBANK.NS", "KOTAKBANK.NS"],
}
METRICS = {  # our name: Yahoo field
    "pe_ratio": "trailingPE",
    "price_to_book": "priceToBook",
    "return_on_equity_pct": "returnOnEquity",
    "profit_margin_pct": "profitMargins",
}
PERCENT_FIELDS = {"return_on_equity_pct", "profit_margin_pct"}


@cache.memoize(expire=86400)  # company ratios change slowly: keep for 1 day
def fetch_info(ticker: str) -> dict:
    info = yf.Ticker(ticker).info
    if not info or info.get("quoteType") is None:
        raise ValueError(f"No company data for {ticker}")
    return {name: info.get(field) for name, field in METRICS.items()}


def clean(name: str, value):
    """A number, or None when Yahoo has no usable value."""
    if not isinstance(value, (int, float)) or value != value:
        return None
    return round(value * 100, 2) if name in PERCENT_FIELDS else round(float(value), 2)


def compare(ticker: str, infos: dict) -> dict:
    """infos maps ticker -> {metric: raw value}, with ticker itself included."""
    result = {}
    for metric in METRICS:
        values = {t: clean(metric, info.get(metric)) for t, info in infos.items()}
        peers = {t: v for t, v in values.items() if t != ticker and v is not None}
        own = values[ticker]
        if own is None or len(peers) < 2:
            result[metric] = {"value": own, "status": "unavailable (too little data)",
                              "peer_values": peers}
            continue
        mid = median(peers.values())
        rank = 1 + sum(v > own for v in peers.values())
        gap = None if mid == 0 else round((own - mid) / abs(mid) * 100, 1)
        result[metric] = {"value": own, "peer_median": round(mid, 2),
                          "gap_vs_median_pct": gap,
                          "outlier": gap is not None and abs(gap) > 50,
                          "rank_highest_first": f"{rank} of {len(peers) + 1}",
                          "peer_values": peers}
    return result


@mcp.tool
def compare_peers(ticker: str) -> dict:
    """Compare a stock's P/E, price-to-book, ROE and margin with its peer group."""
    ticker = ticker.strip().upper()
    group = next((g for g in PEER_GROUPS.values() if ticker in g), None)
    if group is None:
        raise ValueError(f"{ticker} is not in PEER_GROUPS. Ask the user to add it.")
    peers = [t for t in group if t != ticker]
    infos = {t: fetch_info(t) for t in [ticker, *peers[:5]]}
    metrics = compare(ticker, infos)
    lines = []
    for name, m in metrics.items():
        gap = m.get("gap_vs_median_pct")
        if gap is None:
            lines.append(f"{name}: unavailable")
            continue
        side = "above" if gap > 0 else "below"
        lines.append(f"{name}: {m['value']} vs peer median {m['peer_median']} "
                     f"({abs(gap)}% {side}); rank {m['rank_highest_first']} highest first")
    return {
        "ticker": ticker,
        "peers": peers[:5],
        "summary_lines": lines,
        "metrics": metrics,
        "meaning": "gap_vs_median_pct is how far the stock is from the peer median. "
                   "outlier means the gap is over 50%. It is not a buy or sell signal. "
                   "Yahoo's ratio data is unofficial and can be missing or out of date.",
    }


if __name__ == "__main__":
    mcp.run()