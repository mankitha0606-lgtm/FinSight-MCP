"""MCP activity: only calls that really happened, plus an on-demand server check."""
import asyncio
import re
import sys
import time
from pathlib import Path
from statistics import median

import streamlit as st
from fastmcp import Client
from fastmcp.client.transports import StdioTransport

import activity
from safety import safe_markdown

HERE = Path(__file__).resolve().parent.parent

st.set_page_config(page_title="FinSight - MCP Activity", layout="wide")
st.title("MCP Activity")
st.caption("Read from the project's logs. Tool servers start when needed and stop afterwards.")


def clean(text: str) -> str:
    return re.sub(r"[^\w .,\-]", "", text)[:60]


turns = st.session_state.get("turns", [])
if turns:
    turn = turns[-1]
    st.subheader("Path of your latest question")
    used = [name for name, _, _ in turn["results"]]
    failed = sum(" failed after " in line for line in turn["steps"])
    stages = ["Your question", "Keyword router",
              "Servers\n" + "\n".join(clean(s) for s in turn["stats"].get("servers", [])),
              "Tool results\n" + ("\n".join(clean(n) for n in used) or "none")
              + (f"\n{failed} failed" if failed else ""),
              "Checks by code", "Answer"]
    nodes = "".join(f'n{i} [label="{label}"];' for i, label in enumerate(stages))
    edges = "->".join(f"n{i}" for i in range(len(stages)))
    st.graphviz_chart('digraph { rankdir=LR; bgcolor="transparent"; node [shape=box style="rounded,filled" '
                      'fillcolor="#151B31" color="#7C5CFF" fontcolor="#E6E9F5" fontsize=11]; '
                      f'edge [color="#22D3EE"]; {nodes} {edges} }}', width="stretch")

rows = activity.load()
if not rows:
    st.info("No tool calls recorded yet. Ask the Assistant a question first.")
else:
    st.subheader("Execution history")
    chosen = st.multiselect("Server", sorted({r["server"] for r in rows}), placeholder="All servers")
    failures_only = st.toggle("Failed calls only")
    shown = [r for r in rows if (not chosen or r["server"] in chosen)
             and (not failures_only or r["status"] != "success")][:200]
    first, second, third = st.columns(3)
    first.metric("Calls shown", len(shown), border=True)
    second.metric("Failed", sum(r["status"] != "success" for r in shown), border=True)
    third.metric("Median time", f"{median([r['seconds'] for r in shown]):.1f} s" if shown else "n/a", border=True)
    if shown:
        st.dataframe([{k: r[k] for k in ("at", "source", "server", "tool", "status", "seconds")}
                      for r in shown], hide_index=True)
        number = st.selectbox("Details of a call", range(len(shown)),
                              format_func=lambda i: f"{shown[i]['at']}  {shown[i]['tool']}  {shown[i]['status']}")
        st.caption("Arguments")
        st.code(shown[number]["args"], language=None, wrap_lines=True)
        st.caption("Response or error (first 3000 characters)")
        st.code(shown[number]["response"] or "not recorded", language=None, wrap_lines=True)


async def list_tools(file: Path):
    async with Client(StdioTransport(command=sys.executable, args=[str(file)])) as client:
        return await client.list_tools()


st.subheader("Server check")
files = {file.stem.removesuffix("_server"): file for file in sorted(HERE.glob("*_server.py"))}
name = st.selectbox(f"One of {len(files)} servers", list(files))
if st.button("Start it and list its tools"):
    started = time.perf_counter()
    try:
        with st.spinner("Starting the server..."):
            tools = asyncio.run(list_tools(files[name]))
        st.success(f"Started and returned {len(tools)} tool(s) in {time.perf_counter() - started:.1f} s.")
        for tool in tools:
            st.markdown(safe_markdown(f"**{tool.name}**"))
            st.caption(safe_markdown(tool.description or ""))
    except Exception as exc:
        st.error(safe_markdown(f"The server did not start: {exc}"))
