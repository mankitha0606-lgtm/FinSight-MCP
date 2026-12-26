"""Hidden portfolio exposure dashboard."""
import pandas as pd
import plotly.express as px
import streamlit as st

from mcp_client import call_tool

st.set_page_config(page_title="FinSight - Hidden Exposure", layout="wide")
st.title("Hidden Portfolio Exposure")
st.caption("Risks your holdings share, calculated from portfolio.csv and Yahoo Finance data.")


def analyze():
    with st.spinner("Calculating exposures..."):
        try:
            st.session_state.exposure = call_tool("exposure", "analyze_exposure")
        except Exception as exc:
            st.session_state.pop("exposure", None)
            st.error(f"Analysis failed: {exc}")


if st.button("Analyze my portfolio", type="primary"):
    analyze()

data = st.session_state.get("exposure")
if not data:
    st.info("Press Analyze my portfolio to begin.")
    st.stop()

first, second, third = st.columns(3)
first.metric("Holdings", len(data["weights_pct"]))
second.metric("Equal-sized holdings equivalent", data["effective_number_of_holdings"])
third.metric("Alerts", len(data["alerts"]))
for alert in data["alerts"]:
    st.warning(alert)
for problem in data["problems"]:
    st.error(problem)


def donut(rows: list, title: str):
    figure = px.pie(pd.DataFrame(rows), names="name", values="weight_pct", hole=0.6, title=title)
    figure.update_layout(height=320, margin=dict(l=0, r=0, t=40, b=0))
    return figure


left, right = st.columns(2)
left.plotly_chart(donut(data["sector"], "Sector"))
right.plotly_chart(donut(data["industry"], "Industry"))
left, middle, right = st.columns(3)
left.plotly_chart(donut(data["listing_country"], "Country of listing"))
middle.plotly_chart(donut(data["trading_currency"], "Trading currency"))
right.plotly_chart(donut(data["statement_currency"], "Statement currency"))

st.subheader("Correlation between holdings")
matrix = pd.DataFrame(data["correlation_matrix"])
heatmap = px.imshow(matrix, text_auto=".2f", zmin=-1, zmax=1, color_continuous_scale="RdBu_r")
st.plotly_chart(heatmap)
st.caption(f"Daily returns over the last {data['correlation_days']} shared trading days.")

st.subheader("Sensitivity to market factors")
sensitivity = pd.DataFrame(data["factor_sensitivity"])
if not sensitivity.empty:
    grid = sensitivity.pivot(index="ticker", columns="factor", values="correlation")
    st.plotly_chart(px.imshow(grid, text_auto=".2f", zmin=-1, zmax=1, color_continuous_scale="RdBu_r",
                              labels=dict(color="correlation")))
    st.dataframe(sensitivity, hide_index=True)
st.caption(data["meaning"])

st.subheader("Where revenue is earned")
reported = data["reported_revenue_exposure"]
if reported["exposures"]:
    st.plotly_chart(px.bar(pd.DataFrame(reported["exposures"]), x="name", y="portfolio_share_pct",
                           color="category", labels={"portfolio_share_pct": "% of portfolio"}))
    covered = ", ".join(f"{c}: {v}% of portfolio" for c, v in reported["portfolio_covered_pct"].items())
    st.caption(f"Covered - {covered}. The rest is unknown, not zero.")
    with st.expander("Sources"):
        st.dataframe(pd.DataFrame(reported["sources"]), hide_index=True)
else:
    st.info("No revenue exposure recorded. Yahoo does not provide it, so add figures from annual reports below.")
if reported["rows_rejected"]:
    st.warning(f"{reported['rows_rejected']} row(s) in {reported['file']} were ignored as invalid.")

with st.form("add_exposure", clear_on_submit=True):
    st.markdown("**Add a figure from a company report**")
    a, b, c, d = st.columns(4)
    ticker = a.selectbox("Ticker", list(data["weights_pct"]))
    category = b.selectbox("Category", ["geography", "currency", "commodity"])
    name = c.text_input("Name", placeholder="North America")
    share = d.number_input("Share of revenue %", 0.0, 100.0)
    source = st.text_input("Source", placeholder="Annual report 2025-26, PDF page ...")
    if st.form_submit_button("Save"):
        try:
            call_tool("exposure", "save_revenue_exposure",
                      {"ticker": ticker, "category": category, "name": name,
                       "revenue_share_pct": share, "source": source})
            analyze()
            st.rerun()
        except Exception as exc:
            st.error(str(exc))
