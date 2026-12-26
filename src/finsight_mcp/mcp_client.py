"""Call one MCP tool from a dashboard, without the language model, and log what happened."""
import asyncio
import json
import sys
import time
from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import StdioTransport

import storage
from fundamentals import now_text

HERE = Path(__file__).parent


async def _call(server: str, tool: str, args: dict):
    transport = StdioTransport(command=sys.executable, args=[str(HERE / f"{server}_server.py")])
    async with Client(transport) as client:
        result = await client.call_tool(tool, args)
    return json.loads(result.content[0].text)


def call_tool(server: str, tool: str, args: dict | None = None):
    args = args or {}
    started, status, error = time.perf_counter(), "success", None
    try:
        return asyncio.run(_call(server, tool, args))
    except Exception as exc:
        status, error = "failed", str(exc)
        raise
    finally:
        record = {"at": now_text(), "server": server, "tool": tool, "args": args,
                  "status": status, "error": error,
                  "seconds": round(time.perf_counter() - started, 2)}
        with (storage.folder() / "mcp_calls.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
