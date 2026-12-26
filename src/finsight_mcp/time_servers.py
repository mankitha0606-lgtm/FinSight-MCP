"""Show how long each server takes to start. Run from the project root:

    uv run python src/finsight_mcp/time_servers.py
"""
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
rows = []
for path in sorted(HERE.glob("*_server.py")):
    started = time.time()
    done = subprocess.run([sys.executable, "-c", f"import {path.stem}"], cwd=HERE,
                          capture_output=True, text=True)
    rows.append((time.time() - started, path.stem, "ok" if done.returncode == 0 else "FAILED"))
for seconds, name, status in sorted(rows, reverse=True):
    print(f"{seconds:6.1f} s  {name:20} {status}")
print(f"{sum(r[0] for r in rows):6.1f} s  total if all start one after another")