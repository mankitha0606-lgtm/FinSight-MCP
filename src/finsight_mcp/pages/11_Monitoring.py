"""Continuous financial intelligence."""
import streamlit as st

from mcp_client import call_tool
from safety import safe_markdown

st.set_page_config(page_title="FinSight - Monitoring", layout="wide")
st.title("Monitoring")
st.caption("Prices, risk, news, results dates, corporate actions, economic indicators and RBI releases.")

if st.button("Check now", type="primary"):
    with st.spinner("Checking..."):
        try:
            result = call_tool("monitor", "run_monitor")
            st.success(result["summary_text"])
            for problem in result["problems"]:
                st.warning(problem)
        except Exception as exc:
            st.error(str(exc))

period = st.radio("Report", ["daily", "weekly"], horizontal=True)
try:
    data = call_tool("monitor", "monitoring_report", {"period": period})
except Exception as exc:
    st.error(str(exc))
    st.stop()
st.caption(f"Last check: {data['last_run'] or 'never'} (UTC)")
st.download_button("Download report", safe_markdown(data["report"]), file_name=f"finsight_{period}.md")
with st.container(border=True):
    st.text(data["report"])
with st.expander("Earlier items"):
    st.dataframe([{"Found (UTC)": e["found_at"], "Type": e["category"], "What": e["text"]}
                  for e in data["events"]], hide_index=True)
