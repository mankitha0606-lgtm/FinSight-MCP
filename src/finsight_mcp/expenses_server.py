"""MCP server: understand your own spending from a bank CSV. All numbers come from code."""
import csv
import re
from calendar import monthrange
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median

from fastmcp import FastMCP

mcp = FastMCP("expenses")
CSV_FILE = Path(__file__).parent / "expenses.csv"  # columns: date, description, amount (spending is negative)

# Categories come from keywords in the description. Edit freely. Anything else is "Other".
CATEGORIES = {
    "Rent": ["rent"],
    "Groceries": ["bigbasket", "dmart", "grocery", "blinkit", "zepto"],
    "Food delivery": ["swiggy", "zomato"],
    "Transport": ["uber", "ola", "metro", "petrol", "fuel"],
    "Utilities": ["electricity", "broadband", "airtel", "jio", "water bill"],
    "Shopping": ["amazon", "flipkart", "myntra"],
    "Entertainment": ["netflix", "spotify", "bookmyshow"],
    "Health": ["pharmacy", "apollo", "hospital", "clinic"],
}
FIXED = {"Rent"}  # paid once a month, so not projected by daily run-rate


def categorize(description: str) -> str:
    text = description.lower()
    for category, words in CATEGORIES.items():
        if any(re.search(r"\b" + re.escape(w) + r"\b", text) for w in words):
            return category
    return "Other"


def load_transactions() -> list:
    rows = []
    with CSV_FILE.open(newline="", encoding="utf-8-sig") as f:
        for number, row in enumerate(csv.DictReader(f), start=2):
            try:
                when = datetime.strptime(row["date"].strip(), "%Y-%m-%d").date()
                amount, description = float(row["amount"]), row["description"].strip()
            except (KeyError, ValueError, AttributeError) as exc:
                raise ValueError(f"Bad row {number} in expenses.csv: {exc!r}")
            rows.append({"date": when, "description": description, "amount": amount,
                         "category": categorize(description) if amount < 0 else "Income"})
    if not rows:
        raise ValueError("expenses.csv has no rows")
    return rows


def month_of(d) -> str:
    return d.strftime("%Y-%m")


def spending_by_category(rows: list, month: str) -> dict:
    totals = defaultdict(float)
    for r in rows:
        if r["amount"] < 0 and month_of(r["date"]) == month:
            totals[r["category"]] += -r["amount"]
    return dict(totals)


def pick_month(rows: list, month):
    months = sorted({month_of(r["date"]) for r in rows})
    month = month or months[-1]
    if month not in months:
        raise ValueError(f"No data for {month}. Data covers {months[0]} to {months[-1]}.")
    return month, months


def flag_unusual(rows: list, threshold: float) -> list:
    """Unusually large single payments, judged against the same category's typical payment.
    Uses the median and the median absolute deviation, which a single large payment cannot distort."""
    by_category = defaultdict(list)
    for r in rows:
        if r["amount"] < 0:
            by_category[r["category"]].append(r)
    flagged = []
    for category, items in by_category.items():
        amounts = [-r["amount"] for r in items]
        if len(amounts) < 6:
            continue  # too few payments to say what is typical
        typical = median(amounts)
        mad = median(abs(a - typical) for a in amounts)
        for r, amount in zip(items, amounts):
            if mad > 0:
                score = 0.6745 * (amount - typical) / mad
                unusual = score > threshold
            else:  # every payment almost identical: fall back to a simple multiple
                unusual = amount > 1.5 * typical
            if unusual:
                flagged.append({"date": str(r["date"]), "description": r["description"],
                                "category": category, "amount": round(amount, 2),
                                "typical_amount": round(typical, 2),
                                "times_typical": round(amount / typical, 1)})
    return sorted(flagged, key=lambda f: f["times_typical"], reverse=True)[:10]


@mcp.tool
def summarize_expenses(month: str | None = None) -> dict:
    """Spending by category for one month (YYYY-MM, default the latest month in the data)."""
    rows = load_transactions()
    month, months = pick_month(rows, month)
    this = spending_by_category(rows, month)
    total = sum(this.values())
    earlier = [m for m in months if m < month]
    categories = []
    for category, spent in sorted(this.items(), key=lambda item: item[1], reverse=True):
        average = (sum(spending_by_category(rows, m).get(category, 0) for m in earlier) / len(earlier)
                   if earlier else None)
        categories.append({"category": category, "spent": round(spent, 2),
                           "share_pct": round(spent / total * 100, 1),
                           "earlier_monthly_average": None if average is None else round(average, 2)})
    last_day = max(r["date"] for r in rows if month_of(r["date"]) == month)
    partial = last_day.day < monthrange(last_day.year, last_day.month)[1]
    lines = [f"{c['category']}: Rs {c['spent']:,.0f} ({c['share_pct']}% of spending)" for c in categories[:3]]
    return {
        "month": month, "total_spent": round(total, 2),
        "income": round(sum(r["amount"] for r in rows if r["amount"] > 0 and month_of(r["date"]) == month), 2),
        "data_ends_on": str(last_day), "month_is_partial": partial,
        "categories": categories,
        "other_share_pct": round(this.get("Other", 0) / total * 100, 1),
        "monthly_totals": [{"month": m, "spent": round(sum(spending_by_category(rows, m).values()), 2)}
                           for m in months],
        "summary_lines": lines,
        "meaning": "Categories come from keywords in the description; 'Other' is spending the "
                   "keywords did not recognise. A partial month is not comparable with full months.",
    }


@mcp.tool
def find_unusual_expenses(threshold: float = 3.5) -> dict:
    """List single payments far larger than is typical for their category."""
    if not 2 <= threshold <= 10:
        raise ValueError("threshold must be between 2 and 10")
    flagged = flag_unusual(load_transactions(), threshold)
    return {"threshold": threshold, "unusual": flagged,
            "meaning": "A payment is flagged when it is much larger than the median payment in its "
                       "category (categories need at least 6 payments). Flagged does not mean wrong: "
                       "a one-off purchase is normal. Check each one."}


@mcp.tool
def project_month_end(month: str | None = None) -> dict:
    """Straight-line estimate of a month's total spending from the days covered so far."""
    rows = load_transactions()
    month, months = pick_month(rows, month)
    this = [r for r in rows if r["amount"] < 0 and month_of(r["date"]) == month]
    last_day = max(r["date"] for r in rows if month_of(r["date"]) == month)
    days_in_month = monthrange(last_day.year, last_day.month)[1]
    spent = sum(-r["amount"] for r in this)
    earlier = [m for m in months if m < month]
    average = (sum(sum(spending_by_category(rows, m).values()) for m in earlier) / len(earlier)
               if earlier else None)
    result = {"month": month, "data_ends_on": str(last_day), "spent_so_far": round(spent, 2),
              "earlier_months_average_total": None if average is None else round(average, 2)}
    if last_day.day == days_in_month:
        result.update(complete=True, summary_text=f"{month} is complete: total spending Rs {spent:,.0f}.")
        return result
    fixed = sum(-r["amount"] for r in this if r["category"] in FIXED)
    variable_rate = (spent - fixed) / last_day.day
    projected = fixed + variable_rate * days_in_month
    result.update(
        complete=False, days_covered=last_day.day, days_in_month=days_in_month,
        projected_total=round(projected, 2),
        summary_text=(f"By {last_day}, Rs {spent:,.0f} was spent. At the same daily pace for "
                      f"everything except rent, the month would end near Rs {projected:,.0f}. "
                      "This is a straight-line estimate, not a forecast."),
        meaning="Rent is treated as already paid; everything else is scaled by days. "
                "Large one-off payments or bills due late in the month make this inaccurate.")
    return result


if __name__ == "__main__":
    mcp.run()