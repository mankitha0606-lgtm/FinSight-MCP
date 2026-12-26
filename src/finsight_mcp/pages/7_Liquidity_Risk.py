"""Liquidity and exit risk."""
import streamlit as st

from mcp_client import call_tool
from portfolio_server import load_holdings

COLORS = {"low": "green", "medium": "orange", "high": "red"}

st.set_page_config(page_title="FinSight - Liquidity Risk", layout="wide")
st.title("Liquidity and Exit Risk")
st.caption("How long would selling take, and what might it cost?")

participation = st.slider("Largest share of a day's volume you would sell (%)", 1, 50, 10)
quantities = {}
try:
    holdings = load_holdings()
except Exception as exc:
    st.error(str(exc))
    st.stop()
with st.expander("Try a bigger position (does not change portfolio.csv)"):
    for ticker, quantity in holdings.items():
        quantities[ticker] = st.number_input(f"{ticker} shares", min_value=1.0, value=float(quantity),
                                             step=100.0, format="%.0f")

if st.button("Analyze", type="primary"):
    with st.spinner("Reading a year of trading..."):
        try:
            st.session_state.liquidity = call_tool("liquidity", "analyze_liquidity",
                                                   {"participation_pct": participation, "quantities": quantities})
        except Exception as exc:
            st.session_state.pop("liquidity", None)
            st.error(str(exc))

data = st.session_state.get("liquidity")
if data:
    st.write(data["summary_text"])
    for problem in data["problems"]:
        st.warning(problem)
    for row in data["holdings"]:
        with st.container(border=True):
            color = COLORS[row["risk"]]
            st.markdown(f"**{row['ticker']}** :{color}-badge[{row['risk'].title()} exit risk]")
            st.caption(f"{row['quantity']:,.0f} shares, value {row['position_value']:,.0f}. "
                       f"Spread {row['spread_pct']}% ({row['spread_source']}). Data to {row['data_to']}.")
            for column, key, title in zip(st.columns(2), ["normal", "stressed"], ["Normal", "Stressed"]):
                case = row[key]
                column.markdown(f"**{title}**")
                column.write(f"Days to sell: {case['days_to_sell']:g}  \n"
                             f"Position vs daily volume: {case['position_pct_of_volume']:g}%  \n"
                             f"Slippage: {case['slippage_pct']:g}% (about {case['slippage_cost']:,.0f})")
    st.caption(f"{data['meaning']} Calculated {data['calculated_at']} (UTC).")
