"""What-if event simulator."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from mcp_client import call_tool

LABELS = {"nifty_pct": "Nifty 50 (%)", "usd_inr_pct": "USD/INR (%, up = weaker rupee)",
          "oil_pct": "Brent oil (%)", "us10y_points": "US 10-year yield (points)"}

st.set_page_config(page_title="FinSight - Event Simulator", layout="wide")
st.title("Event Simulator")
st.caption("Estimate what a hypothetical event might do to your portfolio, from past co-movement.")

if "scenarios" not in st.session_state:
    try:
        st.session_state.scenarios = call_tool("simulator", "list_scenarios")
    except Exception as exc:
        st.error(str(exc))
        st.stop()
presets = {s["name"]: s for s in st.session_state.scenarios["scenarios"]}
limits = st.session_state.scenarios["limits"]

names = st.multiselect("Scenarios to compare (up to 6)", list(presets), default=["Crude oil up 20%"],
                       max_selections=6)
chosen = []
for name in names:
    preset = presets[name]
    with st.expander(f"{name} - assumptions", expanded=len(names) == 1):
        st.caption(f"{preset['basis']}. Change any number to match your own view.")
        columns = st.columns(4)
        shocks = {key: column.number_input(LABELS[key], float(limits[key][0]), float(limits[key][1]),
                                           float(preset["shocks"].get(key, 0)), key=f"{name}_{key}")
                  for column, key in zip(columns, LABELS)}
        chosen.append({"name": name, "shocks": shocks})

if st.button("Run simulation", type="primary", disabled=not chosen):
    with st.spinner("Fitting sensitivities..."):
        try:
            st.session_state.simulation = call_tool("simulator", "simulate_events", {"scenarios": chosen})
        except Exception as exc:
            st.session_state.pop("simulation", None)
            st.error(str(exc))

simulation = st.session_state.get("simulation")
if simulation:
    results = [r for r in simulation["results"] if r["portfolio"]["impact_pct"] is not None]
    if not results:
        st.warning("Not enough price history to estimate any scenario.")
        st.stop()
    for start in range(0, len(results), 3):
        for column, result in zip(st.columns(3), results[start:start + 3]):
            p = result["portfolio"]
            with column.container(border=True):
                st.metric(result["name"], f"{p['impact_pct']:+}%")
                st.caption(f"Likely range {p['low_pct']:+}% to {p['high_pct']:+}%. "
                           f"These factors explain {p['r_squared']:.0%} of past weekly moves.")
    figure = go.Figure(go.Bar(
        x=[r["name"] for r in results], y=[r["portfolio"]["impact_pct"] for r in results],
        error_y=dict(type="data", array=[r["portfolio"]["high_pct"] - r["portfolio"]["impact_pct"] for r in results])))
    figure.update_layout(height=320, margin=dict(l=0, r=0, t=10, b=0), yaxis_title="Portfolio impact (%)")
    st.plotly_chart(figure)
    st.subheader("By holding")
    for result in results:
        st.markdown(f"**{result['name']}**")
        for warning in result["warnings"]:
            st.warning(warning)
        st.dataframe(pd.DataFrame(result["holdings"]), hide_index=True)
    st.caption(f"{simulation['meaning']} Calculated {simulation['calculated_at']} (UTC).")
