"""MCP server: capital gains from a trade history, for listed Indian shares. Indicative only."""
import csv
from calendar import monthrange
from collections import defaultdict, deque
from datetime import date, datetime
from pathlib import Path

from fastmcp import FastMCP

mcp = FastMCP("tax")
TRADES_FILE = Path(__file__).parent / "trades.csv"  # columns: date, ticker, side (BUY/SELL), quantity, price

# Listed equity with STT paid. These rates were checked on 2026-12-19 against secondary sources
# (CA firm and tax-calculator websites), not the Income Tax Department's own text.
RATES = {"short_term_rate_pct": 20.0, "long_term_rate_pct": 12.5,
         "long_term_exemption": 125_000, "cess_pct": 4.0, "long_term_after_months": 12}
RULES_NOTE = ("Rates for listed Indian equity (STT paid), held more than 12 months for long-term. "
              "Checked 2026-12-19 against secondary sources, not the Income Tax Department. "
              "Verify with a Chartered Accountant before filing.")
NOT_INCLUDED = ["surcharge", "brokerage and STT in the cost", "other income", "losses carried forward "
                "from earlier years", "corporate actions such as splits and bonus shares"]
NEW_RATES_FROM = date(2024, 7, 23)   # sales before this date were taxed at different rates
GRANDFATHER_BEFORE = date(2018, 2, 1)  # shares bought before this date have special cost rules


def add_months(d: date, months: int) -> date:
    year, month = divmod(d.month - 1 + months, 12)
    year, month = d.year + year, month + 1
    return date(year, month, min(d.day, monthrange(year, month)[1]))


def is_long_term(bought: date, sold: date) -> bool:
    return sold > add_months(bought, RATES["long_term_after_months"])


def financial_year(d: date) -> str:
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def load_trades() -> list:
    trades = []
    with TRADES_FILE.open(newline="", encoding="utf-8-sig") as f:
        for number, row in enumerate(csv.DictReader(f), start=2):
            try:
                trade = {"date": datetime.strptime(row["date"].strip(), "%Y-%m-%d").date(),
                         "ticker": row["ticker"].strip().upper(), "side": row["side"].strip().upper(),
                         "quantity": float(row["quantity"]), "price": float(row["price"])}
            except (KeyError, ValueError, AttributeError) as exc:
                raise ValueError(f"Bad row {number} in trades.csv: {exc!r}")
            if trade["side"] not in {"BUY", "SELL"} or trade["quantity"] <= 0 or trade["price"] <= 0:
                raise ValueError(f"Bad row {number} in trades.csv: side must be BUY or SELL; "
                                 "quantity and price must be above 0")
            trades.append(trade)
    if not trades:
        raise ValueError("trades.csv has no rows")
    return trades


def match_fifo(trades: list) -> list:
    """Match each sale with the oldest purchases first. Returns one entry per matched lot."""
    held = defaultdict(deque)
    realised = []
    for t in sorted(trades, key=lambda t: (t["date"], t["side"] != "BUY")):  # buys before sells on a day
        if t["side"] == "BUY":
            held[t["ticker"]].append([t["date"], t["quantity"], t["price"]])
            continue
        if t["date"] < NEW_RATES_FROM:
            raise ValueError(f"Sale of {t['ticker']} on {t['date']} is before {NEW_RATES_FROM}, when "
                             "different rates applied. Not supported.")
        remaining = t["quantity"]
        while remaining > 1e-9:
            if not held[t["ticker"]]:
                raise ValueError(f"Sold more {t['ticker']} than held on {t['date']}")
            lot = held[t["ticker"]][0]
            if lot[0] < GRANDFATHER_BEFORE:
                raise ValueError(f"{t['ticker']} bought before {GRANDFATHER_BEFORE} needs special "
                                 "cost rules. Not supported.")
            used = min(remaining, lot[1])
            realised.append({
                "ticker": t["ticker"], "buy_date": str(lot[0]), "sell_date": str(t["date"]),
                "quantity": round(used, 4), "buy_price": lot[2], "sell_price": t["price"],
                "gain": round((t["price"] - lot[2]) * used, 2),
                "term": "long" if is_long_term(lot[0], t["date"]) else "short",
                "financial_year": financial_year(t["date"])})
            lot[1] -= used
            remaining -= used
            if lot[1] <= 1e-9:
                held[t["ticker"]].popleft()
    return realised


def tax_for_year(lots: list) -> dict:
    """Indicative tax for one financial year, with the loss set-off rules.
    A short-term loss can offset short- and long-term gains; a long-term loss only long-term gains."""
    short = round(sum(l["gain"] for l in lots if l["term"] == "short"), 2)
    long_ = round(sum(l["gain"] for l in lots if l["term"] == "long"), 2)
    short_taxable, long_after, carry_short, carry_long = short, long_, 0.0, 0.0
    if short >= 0:
        if long_ < 0:
            carry_long, long_after = -long_, 0.0
    else:
        short_taxable = 0.0
        if long_ > 0:
            used = min(-short, long_)
            long_after, carry_short = long_ - used, -short - used
        else:
            carry_short, carry_long, long_after = -short, max(-long_, 0.0), 0.0
    exemption_used = min(long_after, RATES["long_term_exemption"])
    long_taxable = max(0.0, long_after - RATES["long_term_exemption"])
    tax = short_taxable * RATES["short_term_rate_pct"] / 100 + long_taxable * RATES["long_term_rate_pct"] / 100
    cess = tax * RATES["cess_pct"] / 100
    return {"short_term_net": short, "long_term_net": long_,
            "short_term_taxable": round(short_taxable, 2), "long_term_after_setoff": round(long_after, 2),
            "long_term_exemption_used": round(exemption_used, 2), "long_term_taxable": round(long_taxable, 2),
            "tax_before_cess": round(tax, 2), "cess": round(cess, 2), "indicative_tax": round(tax + cess, 2),
            "short_term_loss_carry_forward": round(carry_short, 2),
            "long_term_loss_carry_forward": round(carry_long, 2)}


@mcp.tool
def summarize_capital_gains(financial_year_label: str | None = None) -> dict:
    """Capital gains and indicative tax per financial year (for example 2025-26) from trades.csv."""
    lots = match_fifo(load_trades())
    years = sorted({l["financial_year"] for l in lots})
    if financial_year_label:
        if financial_year_label not in years:
            raise ValueError(f"No sales in {financial_year_label}. Years with sales: {', '.join(years)}")
        years = [financial_year_label]
    per_year, lines = [], []
    for fy in years:
        result = {"financial_year": fy, **tax_for_year([l for l in lots if l["financial_year"] == fy])}
        per_year.append(result)
        lines.append(f"FY {fy}: short-term net Rs {result['short_term_net']:,.0f}, long-term net "
                     f"Rs {result['long_term_net']:,.0f}, indicative tax Rs {result['indicative_tax']:,.0f} "
                     "including 4% cess.")
    return {"financial_years": per_year, "summary_lines": lines, "rates": RATES, "rules_note": RULES_NOTE,
            "not_included": NOT_INCLUDED,
            "sales": [l for l in lots if l["financial_year"] in years][:25],
            "meaning": "Indicative only, not tax advice. Gains use first-in-first-out matching. "
                       "Verify the rates and your own situation with a Chartered Accountant."}


if __name__ == "__main__":
    mcp.run()