"""Overview: the portfolio at a glance, recent activity and quick links."""
import streamlit as st

import activity
import viz
from mcp_client import call_tool
from safety import safe_markdown

st.set_page_config(page_title="FinSight - Overview", layout="wide")
st.title("Overview")
st.caption("Read-only and educational, not financial advice.")

if st.button("Load my portfolio", type="primary"):
    with st.spinner("Fetching prices and calculating..."):
        try:
            st.session_state.overview = {
                name: call_tool("portfolio", name) for name in ("get_allocation", "get_risk", "get_risk_drivers")}
        except Exception as exc:
            st.session_state.pop("overview", None)
            st.error(safe_markdown(f"Could not load: {exc}"))

data = st.session_state.get("overview")
if data:
    viz.risk(data["get_risk"], "overview-risk")
    left, right = st.columns(2)
    with left:
        st.markdown("**Allocation**")
        viz.allocation(data["get_allocation"], "overview-allocation")
    with right:
        viz.risk_drivers(data["get_risk_drivers"], "overview-drivers")
else:
    st.info("Press Load my portfolio to see your allocation and risk.")

st.subheader("Go to")
links = [("pages/3_Hidden_Exposure.py", "Hidden exposure", ":material/hub:"),
         ("pages/5_Claim_Investigation.py", "Check a claim", ":material/search:"),
         ("pages/11_Monitoring.py", "What changed", ":material/notifications:"),
         ("pages/14_Trust_Center.py", "Trust Center", ":material/verified_user:")]
for column, (path, label, icon) in zip(st.columns(len(links)), links):
    with column.container(border=True):
        st.page_link(path, label=label, icon=icon)

left, right = st.columns(2)
with left:
    st.subheader("Recent questions")
    turns = st.session_state.get("turns", [])
    if not turns:
        st.caption("No questions yet in this session.")
    for turn in reversed(turns[-5:]):
        st.text(turn["question"])
with right:
    st.subheader("Recent tool calls")
    rows = activity.load()[:5]
    if rows:
        st.dataframe([{k: r[k] for k in ("at", "server", "tool", "status")} for r in rows], hide_index=True)
    else:
        st.caption("No tool calls recorded yet.")
