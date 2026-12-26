"""Earnings surprise tracker."""
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from mcp_client import call_tool

STATUS = {"positive": ("green", "Positive surprise"), "negative": ("red", "Negative surprise"),
          "in_line": ("blue", "In line"), "waiting": ("gray", "Waiting for results"),
          "not_comparable": ("orange", "Not comparable")}
NAMES = {"revenue": "Revenue", "net_profit": "Net profit", "operating_margin_pct": "Operating margin %"}

st.set_page_config(page_title="FinSight - Earnings Surprise", layout="wide")
st.title("Earnings Surprise Tracker")
st.caption("What was expected, what was reported, and how guidance has changed.")


def run(tool: str, args: dict):
    try:
        return call_tool("earnings", tool, args)
    except Exception as exc:
        st.error(str(exc))
        return None


def amount(value, metric):
    if value is None:
        return "-"
    return f"{value:.2f}%" if metric.endswith("pct") else f"{value:,.0f}"


ticker = st.text_input("Ticker", value="INFY.NS").strip().upper()
if st.button("Load earnings", type="primary", disabled=not ticker):
    with st.spinner("Fetching estimates and results..."):
        st.session_state.earnings = run("track_earnings", {"ticker": ticker})

data = st.session_state.get("earnings")
if not data or data["ticker"] != ticker:
    st.stop()

st.write(data["summary_text"])
history = data["eps_history"]
if history:
    quarters = [h["period_end"] for h in history]
    figure = go.Figure([go.Bar(name="Expected EPS", x=quarters, y=[h["eps_estimate"] for h in history]),
                        go.Bar(name="Actual EPS", x=quarters, y=[h["eps_actual"] for h in history])])
    figure.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0), xaxis_type="category")
    st.plotly_chart(figure)
    st.dataframe(pd.DataFrame(history), hide_index=True)

st.subheader("Revenue, profit and margin")
if not data["comparisons"]:
    st.write("No expectations saved yet.")
for row in data["comparisons"]:
    color, label = STATUS[row["status"]]
    with st.container(border=True):
        st.markdown(f":{color}-badge[{label}] **{NAMES[row['metric']]}, quarter ending {row['period_end']}**")
        unit = "" if row["metric"].endswith("pct") else f" {row['currency']}"
        st.write(f"Expected {amount(row['value'], row['metric'])}{unit}. "
                 f"Actual {amount(row['actual'], row['metric'])}. {row['explanation']}")
        st.caption(f"Source: {row['source']}. Saved {row['recorded_at'][:10]}.")

with st.expander("Add an expectation (profit, margin or your own revenue figure)"):
    with st.form("expectation", clear_on_submit=True):
        period = st.date_input("Quarter end", value=date(date.today().year, 12, 31))
        metric = st.selectbox("Measure", list(NAMES), format_func=NAMES.get)
        value = st.number_input("Expected value (full amount, not crore)", value=None, format="%.2f")
        currency = st.text_input("Currency", value=data["statement_currency"] or "INR")
        source = st.text_input("Source (link or document and page)")
        actual = st.number_input("Actual value (only if the currency differs from the results)",
                                 value=None, format="%.2f")
        if st.form_submit_button("Save expectation"):
            if value is None:
                st.error("Enter the expected value.")
            elif run("record_expectation", {"ticker": ticker, "period_end": str(period), "metric": metric,
                                            "value": value, "currency": currency, "source": source,
                                            "actual_value": actual}):
                st.session_state.earnings = run("track_earnings", {"ticker": ticker})
                st.rerun()

st.subheader("Management guidance")
if data["guidance"]:
    st.dataframe(pd.DataFrame(data["guidance"]).drop(columns="ticker"), hide_index=True)
else:
    st.write("No guidance saved. Yahoo does not provide it, so add it from company announcements.")
with st.form("guidance", clear_on_submit=True):
    fiscal = st.text_input("Fiscal period", placeholder="FY27")
    low_column, high_column = st.columns(2)
    low = low_column.number_input("Growth guidance, low (%)", value=0.0)
    high = high_column.number_input("Growth guidance, high (%)", value=0.0)
    where = st.text_input("Source (announcement and date)")
    if st.form_submit_button("Save guidance"):
        if run("record_guidance", {"ticker": ticker, "fiscal_period": fiscal, "low_pct": low,
                                   "high_pct": high, "source": where}):
            st.session_state.earnings = run("track_earnings", {"ticker": ticker})
            st.rerun()
st.caption(f"{data['meaning']} Retrieved {data['retrieved_at']} (UTC).")
