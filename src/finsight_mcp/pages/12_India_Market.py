"""India market intelligence."""
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from mcp_client import call_tool
from portfolio_server import load_holdings

st.set_page_config(page_title="FinSight - India Market", layout="wide")
st.title("India Market")


def run(tool: str, args: dict | None = None):
    try:
        return call_tool("india", tool, args)
    except Exception as exc:
        st.error(str(exc))
        return None


def table(rows: list, empty: str):
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True)
    else:
        st.info(empty)


sectors_tab, events_tab, rbi_tab, activity_tab, add_tab = st.tabs(
    ["Sector rotation", "Company events", "RBI", "Exchange activity", "Add data"])

with add_tab:
    st.write("Download a CSV from nseindia.com, then add it here.")
    with st.form("import", clear_on_submit=True):
        kinds = {"FII/DII activity": "fii_dii", "Bulk or block deals": "deals",
                 "Company announcements": "announcements"}
        kind = st.selectbox("What is in the file?", list(kinds))
        upload = st.file_uploader("CSV file", type="csv")
        if st.form_submit_button("Import") and upload:
            result = run("import_exchange_file",
                         {"kind": kinds[kind], "text": upload.getvalue().decode("utf-8-sig", errors="replace")})
            if result:
                st.success(f"Added {result['added']} rows ({result['already_saved']} were already saved).")
    with st.form("shareholding", clear_on_submit=True):
        st.write("Promoter holding, from the company's quarterly shareholding filing")
        ticker = st.selectbox("Holding", list(load_holdings()))
        quarter = st.date_input("Quarter end", value=date.today(), max_value=date.today())
        promoter = st.number_input("Promoter holding (%)", 0.0, 100.0)
        pledged = st.number_input("Pledged, as % of promoter holding", 0.0, 100.0)
        source = st.text_input("Source")
        if st.form_submit_button("Save") and run("record_shareholding", {
                "ticker": ticker, "quarter_end": str(quarter), "promoter_pct": promoter,
                "pledged_pct": pledged, "source": source}):
            st.success("Saved.")

with sectors_tab:
    data = run("sector_rotation")
    if data:
        st.write(data["summary_text"])
        rows = data["sectors"]
        figure = go.Figure(go.Scatter(
            x=[r["ahead_of_nifty_pct"]["3 months"] for r in rows],
            y=[r["ahead_of_nifty_pct"]["1 month"] for r in rows],
            text=[r["sector"] for r in rows], mode="markers+text", textposition="top center",
            marker=dict(size=12)))
        figure.add_hline(y=0)
        figure.add_vline(x=0)
        figure.update_layout(height=460, margin=dict(l=0, r=0, t=10, b=0),
                             xaxis_title="Ahead of Nifty, 3 months (%)", yaxis_title="Ahead of Nifty, 1 month (%)")
        st.plotly_chart(figure)
        st.caption("Top right is leading, top left improving, bottom right weakening, bottom left lagging.")
        table([{"Sector": r["sector"], "Phase": r["phase"], **r["ahead_of_nifty_pct"]} for r in rows], "No data.")
        for problem in data["problems"]:
            st.warning(problem)
        st.caption(data["meaning"])

with events_tab:
    data = run("company_events")
    if data:
        table([{"Holding": c["ticker"], "Next results": c["next_results"], "Ex-dividend": c["ex_dividend_date"]}
               for c in data["companies"]], "No company data.")
        table([{"Holding": c["ticker"], **a} for c in data["companies"] for a in c["recent_actions"]],
              "No recent dividends or splits.")
        for problem in data["problems"]:
            st.warning(problem)
        st.caption(data["meaning"])

with rbi_tab:
    data = run("rbi_updates")
    if data:
        st.write(data["summary_text"])
        only_policy = st.toggle("Monetary policy only")
        for release in data["releases"]:
            if release["about_policy"] or not only_policy:
                st.text(f"{release['published'] or ''}  {release['title']}")
                if (release["link"] or "").startswith("http"):
                    st.link_button("Read", release["link"])
        st.caption(data["meaning"])

with activity_tab:
    data = run("exchange_activity")
    if data:
        st.subheader("FII and DII net buying (rupees crore)")
        if data["flows"]:
            figure = go.Figure([go.Bar(name=f["investor"], x=list(f["daily"]), y=list(f["daily"].values()))
                                for f in data["flows"]])
            figure.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0))
            st.plotly_chart(figure)
        table([{k: v for k, v in f.items() if k != "daily"} for f in data["flows"]], "Import an FII/DII file first.")
        st.subheader("Deals in your holdings")
        table(data["deals"], "No imported deals for your holdings.")
        st.subheader("Announcements")
        table(data["announcements"], "No imported announcements for your holdings.")
        st.subheader("Promoter holding and pledge")
        table(data["promoters"], "Nothing recorded yet.")
        st.caption(data["meaning"])
