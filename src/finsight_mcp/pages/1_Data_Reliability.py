"""Data reliability dashboard."""
import pandas as pd
import streamlit as st

from mcp_client import call_tool

COLORS = {"green": "green", "yellow": "orange", "red": "red", "unknown": "gray"}
WORDS = {"green": "Passed", "yellow": "Warning", "red": "Failed", "unknown": "Not judged"}

st.set_page_config(page_title="FinSight - Data Reliability", layout="wide")
st.title("Data Reliability")
st.caption("Can the data behind an answer be trusted? Every status is decided by fixed rules.")

left, right = st.columns([3, 1], vertical_alignment="bottom")
ticker = left.text_input("Ticker", value="INFY.NS")
check_one = right.button("Check this ticker", type="primary", disabled=not ticker.strip())
check_all = st.button("Check my whole portfolio")

if check_one or check_all:
    with st.spinner("Fetching and checking data..."):
        try:
            if check_all:
                reports = call_tool("reliability", "check_portfolio_data_quality")["holdings"]
            else:
                reports = [call_tool("reliability", "check_data_quality", {"ticker": ticker.strip()})]
            st.session_state.reliability = reports
        except Exception as exc:
            st.session_state.pop("reliability", None)
            st.error(f"Check failed: {exc}")

for report in st.session_state.get("reliability", []):
    status = report["overall_status"]
    st.subheader(f"{report['ticker']}  :{COLORS[status]}-badge[{WORDS[status]}]")
    if not report["sufficient_evidence"]:
        st.error("At least one check failed. Treat conclusions that depend on this data as unsupported.")
    columns = st.columns(4)
    for column, key in zip(columns, ["green", "yellow", "red", "unknown"]):
        column.metric(WORDS[key], report["counts"][key])
    for item in report["checks"]:
        with st.container(border=True):
            st.markdown(f":{COLORS[item['status']]}-badge[{WORDS[item['status']]}] **{item['name']}**")
            st.caption(item["detail"])
    with st.expander("Sources"):
        st.dataframe(pd.DataFrame(report["sources"]), hide_index=True)
        st.caption(f"{report['source_note']} Checked at {report['checked_at']} (UTC). "
                   "Prices and profiles are cached for up to 1 hour, statements for 6.")
