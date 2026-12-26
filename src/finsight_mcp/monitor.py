"""Check for news and changes, then save a report. Meant for Windows Task Scheduler.

    uv run python src/finsight_mcp/monitor.py daily
    uv run python src/finsight_mcp/monitor.py weekly
"""
import sys
from datetime import date

from digest import OUT
from monitor_server import monitoring_report, run_monitor

period = sys.argv[1] if len(sys.argv) > 1 else "daily"
print(run_monitor()["summary_text"])
text = monitoring_report(period)["report"]
OUT.mkdir(exist_ok=True)
path = OUT / f"{period}_{date.today()}.md"
path.write_text(text, encoding="utf-8")
print(text)
print("Saved to", path)
