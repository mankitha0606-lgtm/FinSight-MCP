"""Investment thesis monitor."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from mcp_client import call_tool
from safety import safe_markdown, safe_url

COLORS = {"strengthening": "green", "holding": "blue", "weakening": "orange",
          "invalidated": "red", "insufficient_data": "gray"}
HEALTH = {"green": "Healthy", "yellow": "Needs attention", "red": "Broken assumption", "unknown": "Unknown"}
HEALTH_COLOR = {"green": "green", "yellow": "orange", "red": "red", "unknown": "gray"}
HEALTH_HEX = {"green": "#22c55e", "yellow": "#f59e0b", "red": "#ef4444", "unknown": "#94a3b8"}

st.set_page_config(page_title="FinSight - Thesis Monitor", layout="wide")
st.title("Investment Thesis Monitor")
st.caption("Write down why you hold a stock, then check whether those reasons are still true.")


def run(tool: str, args: dict | None = None):
    try:
        result = call_tool("thesis", tool, args)
    except Exception as exc:
        st.error(str(exc))
        return None
    if tool != "list_theses":
        st.session_state.pop("theses", None)  # something changed: load the list again
    return result


saved = st.session_state.get("theses") or run("list_theses")
if saved is None:
    st.stop()
st.session_state.theses = saved
theses, metrics = saved["theses"], saved["metrics"]

with st.expander("Record a new thesis", expanded=not theses), st.form("new_thesis", border=False):
    ticker = st.text_input("Ticker", placeholder="INFY.NS")
    statement = st.text_area("Why do you hold it?", placeholder="Steady growth with stable margins...")
    st.markdown("**Assumptions** - add a row for each. `manual` is for things like management guidance.")
    rows = st.data_editor(
        pd.DataFrame([{"text": "", "metric": "revenue_yoy_growth_pct", "operator": ">=",
                       "threshold": 5.0, "keywords": ""}]),
        num_rows="dynamic", hide_index=True, key="assumption_rows",
        column_config={
            "text": st.column_config.TextColumn("Assumption", width="medium"),
            "metric": st.column_config.SelectboxColumn("Measured by", options=metrics,
                                                       default="manual", required=True),
            "operator": st.column_config.SelectboxColumn("Must be", options=[">=", "<="], default=">="),
            "threshold": st.column_config.NumberColumn("Threshold"),
            "keywords": st.column_config.TextColumn("Annual report search words"),
        },
    )
    if st.form_submit_button("Save thesis", type="primary"):
        items = [r for r in rows.fillna("").to_dict("records") if str(r["text"]).strip()]
        if run("record_thesis", {"ticker": ticker, "statement": statement, "assumptions": items}):
            st.rerun()

if not theses:
    st.info("No theses yet. Record one above.")
    st.stop()

by_id = {t["id"]: t for t in theses}
# Select by id: a selectbox of dicts can keep returning the copy from before an evaluation.
chosen = by_id[st.selectbox("Thesis", list(by_id),
                            format_func=lambda i: f"{by_id[i]['ticker']} - {by_id[i]['statement'][:70]}")]
st.markdown(f"> {chosen['statement']}")
st.caption(f"Recorded {chosen['created_at'][:10]}")

if st.button("Evaluate now", type="primary"):
    with st.spinner("Checking the latest figures..."):
        if run("evaluate_thesis", {"thesis_id": chosen["id"]}):
            st.rerun()

latest = chosen["latest"]
if not latest:
    st.info("Not evaluated yet. Press Evaluate now.")
else:
    state = latest["health"]
    st.subheader(f"Current health  :{HEALTH_COLOR[state]}-badge[{HEALTH[state]}]")
    st.caption(f"Evaluated {latest['evaluated_at']} (UTC). Source: Yahoo Finance (unofficial).")
    for item in latest["assumptions"]:
        with st.container(border=True):
            label = item["status"].replace("_", " ")
            st.markdown(f":{COLORS[item['status']]}-badge[{label}] **{item['text']}**")
            st.write(item["explanation"])
            if item["period"]:
                st.caption(f"{item['metric']} - figure dated {item['period']}")
            if len(item["series"]) > 1:
                figure = go.Figure(go.Scatter(x=[p["period"] for p in item["series"]],
                                              y=[p["value"] for p in item["series"]],
                                              mode="lines+markers", name=item["metric"]))
                figure.add_hline(y=item["threshold"], line_dash="dash", annotation_text="your threshold")
                figure.update_layout(height=220, margin=dict(l=0, r=0, t=10, b=0))
                st.plotly_chart(figure, key=f"chart_{item['id']}")
            if item["filing_evidence"]:
                with st.expander("Annual report excerpts (keyword matches, not a judgement)"):
                    for hit in item["filing_evidence"]:
                        st.markdown(f"**{hit['filing']}, PDF page {hit['pdf_page']}**")
                        st.text(hit["excerpt"])
            if item["metric"] == "manual":
                with st.form(f"review_{item['id']}", clear_on_submit=True):
                    status = st.selectbox("Your judgement", ["strengthening", "holding", "weakening", "invalidated"])
                    note = st.text_input("What did you find?")
                    source = st.text_input("Source (link or document and page)")
                    if st.form_submit_button("Save review"):
                        if run("review_assumption", {"thesis_id": chosen["id"], "assumption_id": item["id"],
                                                     "status": status, "note": note, "source": source}):
                            run("evaluate_thesis", {"thesis_id": chosen["id"]})
                            st.rerun()

    st.subheader("History")
    history = chosen["history"]
    figure = go.Figure(go.Scatter(
        x=[h["evaluated_at"][:19].replace("T", " at ") for h in history], y=[HEALTH[h["health"]] for h in history],
        mode="lines+markers", marker=dict(size=14, color=[HEALTH_HEX[h["health"]] for h in history])))
    figure.update_layout(height=240, margin=dict(l=0, r=0, t=10, b=0), xaxis_type="category",
                         yaxis=dict(categoryorder="array", categoryarray=list(HEALTH.values())[::-1]))
    st.plotly_chart(figure)
    for snap in reversed(history):
        changes = "; ".join(snap["changes"]) or "No status changes."
        st.markdown(f"**{snap['evaluated_at'][:10]}** - {HEALTH[snap['health']]}. {changes}")

    st.subheader("Headlines since you recorded this")
    st.caption("Third-party news, not official announcements. They do not change any status.")
    if not latest["headlines_since_thesis"]:
        st.write("No headlines naming this company were found.")
    for headline in latest["headlines_since_thesis"]:
        title = safe_markdown(headline["title"])
        link = safe_url(headline["link"])
        text = f"[{title}]({link})" if link else title
        st.markdown(f"- {text} - {safe_markdown(headline['source'])}, {(headline['published'] or '')[:10]}")

with st.expander("Delete this thesis"):
    if st.checkbox("I understand its history will be lost", key=f"confirm_{chosen['id']}"):
        if st.button("Delete"):
            if run("delete_thesis", {"thesis_id": chosen["id"]}):
                st.rerun()
