"""Investment decision journal."""
from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from journal_server import EMOTIONS
from mcp_client import call_tool

st.set_page_config(page_title="FinSight - Decision Journal", layout="wide")
st.title("Decision Journal")
st.caption("Write down the plan when you buy. Compare it with what happened. Entries cannot be edited.")


def run(tool: str, args: dict | None = None):
    try:
        return call_tool("journal", tool, args)
    except Exception as exc:
        st.error(str(exc))
        return None


with st.expander("Record a buy decision"):
    with st.form("decision", clear_on_submit=False):
        ticker = st.text_input("Ticker", placeholder="INFY.NS")
        left, middle, right = st.columns(3)
        entry_date = left.date_input("Entry date", value=date.today(), max_value=date.today())
        entry_price = middle.number_input("Entry price", min_value=0.0, format="%.2f")
        quantity = right.number_input("Shares", min_value=0.0, format="%.0f")
        target = left.number_input("Target price", min_value=0.0, format="%.2f")
        stop = middle.number_input("Stop price (sell if it falls here)", min_value=0.0, format="%.2f")
        horizon = right.date_input("Review by", value=date.today() + timedelta(days=180))
        rationale = st.text_area("Why are you buying?")
        risks = st.text_area("What could go wrong?")
        conditions = st.text_area("When will you sell?")
        emotion = st.selectbox("How do you feel?", EMOTIONS)
        if st.form_submit_button("Save decision"):
            if run("record_decision", {
                    "ticker": ticker, "entry_date": str(entry_date), "entry_price": entry_price,
                    "quantity": quantity, "rationale": rationale, "target_price": target,
                    "stop_price": stop, "horizon_date": str(horizon), "risk_factors": risks,
                    "exit_conditions": conditions, "emotion": emotion}):
                st.session_state.pop("journal", None)
                st.success("Saved.")

if "journal" not in st.session_state:
    with st.spinner("Reviewing your decisions..."):
        st.session_state.journal = run("review_journal")
data = st.session_state.journal
if not data:
    st.stop()
decisions = data["decisions"]
if not decisions:
    st.info("No decisions yet. Record your first one above.")
    st.stop()

st.write(data["summary_text"])
for problem in data["problems"]:
    st.warning(problem)
st.subheader("Repeated behaviour")
if data["patterns"]:
    for pattern in data["patterns"]:
        st.warning(pattern)
else:
    st.write("No repeated pattern found so far.")

measured = [d for d in decisions if d["return_pct"] is not None]
if measured:
    labels = [f"#{d['id']} {d['ticker']}" for d in measured]
    figure = go.Figure([go.Bar(name="Your return %", x=labels, y=[d["return_pct"] for d in measured]),
                        go.Bar(name="Nifty 50 %", x=labels, y=[d["market_return_pct"] for d in measured])])
    figure.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(figure)

st.subheader("History")
for d in reversed(decisions):
    result = "" if d["return_pct"] is None else f", {d['return_pct']:+}%"
    with st.expander(f"#{d['id']} {d['ticker']} - {d['status']}{result} - {d['outcome']}"):
        st.text(f"Bought {d['entry_date']} at {d['entry_price']}. Target {d['target_price']}, "
                f"stop {d['stop_price']}, review by {d['horizon_date']}. Feeling: {d['emotion']}.")
        for label, key in (("Rationale", "rationale"), ("Risks", "risk_factors"),
                           ("Sell when", "exit_conditions")):
            st.markdown(f"**{label}**")
            st.text(d[key] or "-")
        if d["exit"]:
            st.markdown("**Exit**")
            st.text(f"{d['exit']['date']} at {d['exit']['price']}: {d['exit']['reason']}")
        for flag in d["flags"]:
            st.markdown(f":orange-badge[{data['flag_names'][flag]}]")
        for warning in d["warnings"]:
            st.warning(warning)

still_open = {f"#{d['id']} {d['ticker']}": d["id"] for d in decisions if d["status"] == "open"}
if still_open:
    with st.expander("Record a sale"):
        with st.form("close", clear_on_submit=False):
            chosen = st.selectbox("Decision", list(still_open))
            exit_date = st.date_input("Sale date", value=date.today(), max_value=date.today())
            exit_price = st.number_input("Sale price", min_value=0.0, format="%.2f")
            reason = st.text_area("Why did you sell?")
            if st.form_submit_button("Close decision"):
                if run("close_decision", {"decision_id": still_open[chosen], "exit_date": str(exit_date),
                                          "exit_price": exit_price, "reason": reason}):
                    st.session_state.pop("journal", None)
                    st.rerun()
if st.button("Refresh prices"):
    st.session_state.pop("journal", None)
    st.rerun()
st.caption(f"{data['meaning']} Calculated {data['calculated_at']} (UTC).")
