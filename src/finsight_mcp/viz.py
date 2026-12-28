"""Metric cards, charts and evidence, drawn only from what the tools returned. Nothing is made up here."""
import json

import plotly.graph_objects as go
import streamlit as st

from safety import safe_markdown

PURPLE, CYAN = "#7C5CFF", "#22D3EE"
COLORS = [PURPLE, CYAN, "#A78BFA", "#38BDF8", "#818CF8", "#67E8F9", "#C4B5FD", "#94A3B8"]
TITLES = {"pe_ratio": "P/E ratio", "price_to_book": "Price to book",
          "return_on_equity_pct": "Return on equity (%)", "profit_margin_pct": "Profit margin (%)"}


def chart(figure, title: str, key: str):
    figure.update_layout(title=title, template="plotly_dark", height=320, colorway=COLORS,
                         paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                         margin=dict(l=10, r=10, t=48, b=10))
    st.plotly_chart(figure, key=key, theme=None, width="stretch")


def cards(items: list):
    columns = st.columns(len(items))
    for column, (label, value) in zip(columns, items):
        column.metric(label, value, border=True)


def pct(value) -> str:
    return "n/a" if value is None else f"{value}%"


def rupees(value) -> str:
    return "n/a" if value is None else f"Rs {value:,.0f}"


def donut(labels, values, title, key, unit):
    chart(go.Figure(go.Pie(labels=labels, values=values, hole=0.6,
                           hovertemplate="%{label}: %{value}" + unit + "<extra></extra>")), title, key)


def allocation(data, key):
    donut(list(data), list(data.values()), "", key, "%")  # the heading above already names it


def risk(data, key):
    cards([("Total return", pct(data["total_return_pct"])),
           ("Annual volatility", pct(data["annual_volatility_pct"])),
           ("1-day VaR (95%)", pct(data["var_95_1day_pct"]))])
    st.caption(f"{data['days_used']} trading days to {data['last_date']}. The past, not a forecast.")


def risk_drivers(data, key):
    stocks = data["stocks"]
    figure = go.Figure([
        go.Bar(name=label, y=list(stocks), x=[s[field] for s in stocks.values()], orientation="h",
               hovertemplate="%{y}: %{x}%<extra></extra>")
        for label, field in (("Weight", "weight_pct"), ("Share of risk", "risk_share_pct"))])
    figure.update_layout(barmode="group", xaxis_title="%", yaxis_autorange="reversed")
    chart(figure, "Weight against share of risk", key)


def stress(data, key):
    cards([("Assumed market fall", pct(data["market_fall_pct"])),
           ("Estimated portfolio fall", pct(data["estimated_portfolio_fall_pct"]))])
    chart(go.Figure(go.Bar(x=list(data["beta"]), y=list(data["beta"].values()))),
          "Beta to the Nifty 50", key)


def forecast(data, key):
    cards([("Forecast, yearly rate", pct(data["forecast_vol_pct"])),
           ("Last 21 days", pct(data["realised_21d_vol_pct"])),
           ("3-year figure", pct(data["sample_vol_pct"]))])
    st.caption(f"Next {data['horizon_days']} trading days. Middle 80% of simulated paths: "
               f"{data['band_p10_pct']}% to {data['band_p90_pct']}%.")


def correlation(data, key):
    names = list(data)
    values = [[data[column][row] for column in names] for row in names]
    chart(go.Figure(go.Heatmap(x=names, y=names, z=values, zmin=-1, zmax=1, text=values,
                               texttemplate="%{text}",
                               colorscale=[[0, CYAN], [0.5, "#151B31"], [1, PURPLE]])),
          "Correlation (-1 to 1)", key)


def peers(data, key):
    ticker = data["ticker"]
    st.caption(f"{safe_markdown(ticker)} is shown in cyan, its peers in purple.")
    columns = st.columns(2)
    for number, (metric, detail) in enumerate(data["metrics"].items()):
        values = dict(detail.get("peer_values", {}))
        if detail.get("value") is not None:
            values[ticker] = detail["value"]
        figure = go.Figure(go.Bar(x=[name.removesuffix(".NS") for name in values], y=list(values.values()),
                                  marker_color=[CYAN if name == ticker else PURPLE for name in values]))
        title = TITLES.get(metric, metric)
        with columns[number % 2]:
            chart(figure, title, f"{key}-{metric}")


def spending(data, key):
    cards([("Spent", rupees(data["total_spent"])), ("Income", rupees(data["income"])),
           ("Month", data["month"])])
    if data["month_is_partial"]:
        st.caption(f"Incomplete month: data ends on {data['data_ends_on']}.")
    donut([c["category"] for c in data["categories"]], [c["spent"] for c in data["categories"]],
          "Spending by category (Rs)", f"{key}-category", " Rs")
    chart(go.Figure(go.Bar(x=[m["month"] for m in data["monthly_totals"]],
                           y=[m["spent"] for m in data["monthly_totals"]])),
          "Spending by month (Rs)", f"{key}-month")


def unusual(data, key):
    if data["unusual"]:
        st.dataframe(data["unusual"], hide_index=True, key=key)
    else:
        st.caption("No unusual payments were flagged.")


def month_end(data, key):
    items = [("Spent so far", rupees(data["spent_so_far"]))]
    if "projected_total" in data:
        items.append(("Straight-line estimate", rupees(data["projected_total"])))
    cards(items)


def prices(data, key):
    chart(go.Figure(go.Scatter(x=list(data), y=list(data.values()), mode="lines")),
          "Closing price", key)


VIEWS = {  # tool name: (heading, function that draws it)
    "portfolio_get_allocation": ("Allocation", allocation),
    "portfolio_get_risk": ("Portfolio risk", risk),
    "analytics_get_risk": ("Stock risk", risk),
    "portfolio_get_risk_drivers": ("Risk drivers", risk_drivers),
    "portfolio_stress_test": ("Stress test", stress),
    "forecast_forecast_volatility": ("Volatility forecast", forecast),
    "analytics_get_correlation": ("Correlation", correlation),
    "peers_compare_peers": ("Peer comparison", peers),
    "expenses_summarize_expenses": ("Spending", spending),
    "expenses_find_unusual_expenses": ("Unusual payments", unusual),
    "expenses_project_month_end": ("Month end", month_end),
    "market_get_prices": ("Price history", prices),
}


def show_results(results: list, key: str) -> list:
    """Draw every result that has a view. Returns the names drawn."""
    drawn = []
    for number, (name, args, text) in enumerate(results):
        if name not in VIEWS:
            continue
        heading, draw = VIEWS[name]
        subject = args.get("ticker")
        st.markdown(safe_markdown(f"**{heading}: {subject}**" if subject else f"**{heading}**"))
        try:
            draw(json.loads(text), f"{key}-{number}")
            drawn.append(name)
        except (ValueError, KeyError, TypeError, AttributeError):
            st.caption("This result could not be drawn. See it under Evidence.")
    return drawn


def evidence(results: list):
    if not results:
        st.caption("No tool returned data.")
    for number, (name, args, text) in enumerate(results, start=1):
        server, _, tool = name.partition("_")
        with st.container(border=True):
            st.markdown(safe_markdown(f"**{number}. {tool.replace('_', ' ').capitalize()}** "
                                      f"from the `{server}` server"))
            st.caption("Inputs chosen by the model")
            st.text("\n".join(f"{k}: {v}" for k, v in args.items()) or "none")
            try:
                meaning = json.loads(text).get("meaning")
            except (ValueError, AttributeError):
                meaning = None
            if meaning:
                st.caption(safe_markdown(meaning))
            with st.expander("Raw tool output"):
                st.code(text, language="json")
