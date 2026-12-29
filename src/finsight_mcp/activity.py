"""What the MCP tools actually did, read from the two logs the project writes."""
import json
import re
from pathlib import Path

import storage

LOG = Path(__file__).parent / "tools.log"
STAMP = r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d),\d+ "
CALL = re.compile(STAMP + r"CALL (\S+) (.*)$")
RESULT = re.compile(STAMP + r"RESULT (\S+) (\w+) \(([\d.]+)s\) (.*)$")
DONE = re.compile(STAMP + r"DONE [\d.]+s: \d+ tools from (\S+), start-up")


def name_servers(rows: list, servers: list):
    """With one server, tool names have no prefix. With several, each starts with its server."""
    for row in rows:
        name = row["tool"]
        if len(servers) == 1:
            row["server"] = servers[0]
            continue
        server = next((s for s in servers if name.startswith(s + "_")), "")
        if server:
            row["server"], row["tool"] = server, name[len(server) + 1:]


def chat_calls(lines: list) -> list:
    rows, unfinished, arguments = [], [], {}
    for line in lines:
        if match := CALL.match(line):
            arguments.setdefault(match[2], []).append(match[3])
        elif match := RESULT.match(line):
            at, name, status, seconds, response = match.groups()
            sent = arguments.get(name)
            row = {"at": at, "source": "chat", "server": "unknown", "tool": name, "status": status,
                   "seconds": float(seconds), "args": sent.pop(0) if sent else "", "response": response[:3000]}
            rows.append(row)
            unfinished.append(row)
        elif match := DONE.match(line):
            name_servers(unfinished, match[2].split(","))
            unfinished, arguments = [], {}
    return rows


def page_calls(lines: list) -> list:
    rows = []
    for line in lines:
        try:
            r = json.loads(line)
            rows.append({"at": str(r["at"]).replace("T", " ")[:19], "source": "page", "server": r["server"],
                         "tool": r["tool"], "status": "success" if r["status"] == "success" else "error",
                         "seconds": r["seconds"], "args": json.dumps(r["args"]),
                         "response": str(r.get("error") or "")[:3000]})
        except (ValueError, KeyError, TypeError):
            continue
    return rows


def tail(path: Path) -> list:
    return path.read_text(encoding="utf-8", errors="replace")[-1_000_000:].splitlines() if path.exists() else []


def load() -> list:
    """All recorded calls, newest first."""
    rows = chat_calls(tail(LOG)) + page_calls(tail(storage.folder() / "mcp_calls.jsonl"))
    return sorted(rows, key=lambda row: row["at"], reverse=True)
