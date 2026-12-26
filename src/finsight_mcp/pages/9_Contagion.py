"""Portfolio contagion network."""
import math

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from contagion_server import KINDS
from mcp_client import call_tool
from portfolio_server import load_holdings

STYLES = {"Co-movement (statistical)": ("#3b82f6", "solid"), "Documented link": ("#dc2626", "solid"),
          "Same sector": ("#9ca3af", "dot"), "Shared factor": ("#d97706", "dash")}

st.set_page_config(page_title="FinSight - Contagion", layout="wide")
st.title("Portfolio Contagion")
st.caption("If one company or sector index gets into trouble, which holdings might feel it?")


def ring(names: list, radius: float, turn: float = 0.0) -> dict:
    return {n: (radius * math.cos(turn + 2 * math.pi * i / len(names)),
                radius * math.sin(turn + 2 * math.pi * i / len(names))) for i, n in enumerate(names)}


def network(data: dict) -> go.Figure:
    source, rows = data["source"], data["holdings"]
    others = [r for r in rows if r["ticker"] != source]
    shared = sorted({r["sector"] for r in rows} | {f["factor"] for r in rows for f in r["shared_factors"]})
    positions = {source: (0.0, 0.0)}
    if others:
        positions.update(ring([r["ticker"] for r in others], 1.0, math.pi / 2))
    if shared:
        positions.update(ring(shared, 1.8, math.pi / 7))
    edges = {name: [] for name in STYLES}
    for row in rows:
        ticker = row["ticker"]
        if row.get("clear"):
            edges["Co-movement (statistical)"].append((source, ticker))
        if row["documented_links"]:
            edges["Documented link"].append((source, ticker))
        edges["Same sector"].append((ticker, row["sector"]))
        edges["Shared factor"] += [(ticker, f["factor"]) for f in row["shared_factors"]]
    figure = go.Figure()
    for name, pairs in edges.items():
        x, y = [], []
        for a, b in pairs:
            x += [positions[a][0], positions[b][0], None]
            y += [positions[a][1], positions[b][1], None]
        color, dash = STYLES[name]
        width = 4 if name == "Documented link" else 2
        figure.add_trace(go.Scatter(x=x, y=y, mode="lines", name=name, hoverinfo="skip",
                                    line=dict(color=color, dash=dash, width=width)))
    held = {r["ticker"] for r in rows}
    for label, names, color, size in (("Source", [source], "#dc2626", 30),
                                      ("Holding", [n for n in held if n != source], "#2563eb", 24),
                                      ("Sector or factor", shared, "#9ca3af", 14)):
        figure.add_trace(go.Scatter(x=[positions[n][0] for n in names], y=[positions[n][1] for n in names],
                                    text=names, mode="markers+text", textposition="top center", name=label,
                                    hoverinfo="text", marker=dict(size=size, color=color)))
    figure.update_layout(height=560, margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h"),
                         xaxis=dict(visible=False, range=[-2.4, 2.4]), yaxis=dict(visible=False))
    return figure


try:
    holdings = list(load_holdings())
except Exception as exc:
    st.error(str(exc))
    st.stop()
choice = st.selectbox("Where does the trouble start?", holdings + ["Another company or index"])
source = st.text_input("Ticker", placeholder="^CNXIT or WIPRO.NS") if choice not in holdings else choice
shock = st.slider("Size of its fall (%)", 1, 60, 10)

if st.button("Analyze", type="primary", disabled=not source.strip()):
    with st.spinner("Comparing two years of weekly moves..."):
        try:
            st.session_state.contagion = call_tool("contagion", "analyze_contagion",
                                                   {"source": source, "shock_pct": -shock})
        except Exception as exc:
            st.session_state.pop("contagion", None)
            st.error(str(exc))

data = st.session_state.get("contagion")
if data:
    st.subheader(f"{data['source']} falls {abs(data['shock_pct']):g}%")
    st.write(data["summary_text"])
    for problem in data["problems"]:
        st.warning(problem)
    st.plotly_chart(network(data))
    table = pd.DataFrame([{
        "Holding": r["ticker"], "Weight %": r["weight_pct"], "Correlation": r.get("correlation"),
        "Without market": r.get("correlation_without_market"),
        "Estimated move %": r.get("estimated_move_pct"),
        "Avg week when source was worst %": r.get("move_in_worst_weeks_pct"),
        "Clear link": r.get("clear"), "Debt to equity %": r["debt_to_equity_pct"],
        "Documented": "; ".join(f"{x['kind']} ({x['source']})" for x in r["documented_links"]),
    } for r in data["holdings"] if r["ticker"] != data["source"]])
    st.dataframe(table, hide_index=True)
    st.caption(f"{data['meaning']} Calculated {data['calculated_at']} (UTC).")

with st.expander("Add a documented link"):
    with st.form("link", clear_on_submit=True):
        start = st.text_input("Company where trouble starts (ticker or name)")
        end = st.selectbox("Holding it could reach", holdings)
        kind = st.selectbox("Relationship", KINDS)
        description = st.text_input("What is the dependency?")
        proof = st.text_input("Source (annual report and page, or announcement)")
        if st.form_submit_button("Save link"):
            try:
                call_tool("contagion", "record_link", {"from_company": start, "to_ticker": end, "kind": kind,
                                                       "description": description, "source": proof})
                st.success("Saved. Run the analysis again to include it.")
            except Exception as exc:
                st.error(str(exc))
