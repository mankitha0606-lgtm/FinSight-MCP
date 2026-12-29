import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import activity

AT = "2026-12-28 11:00:00,000 "


def test_calls_are_read_from_the_log_and_given_their_server():
    lines = [AT + "CALL explain_move {'ticker': 'INFY.NS'}",
             AT + "RESULT explain_move success (1.5s) [data]",
             AT + "DONE 9.0s: 2 tools from explain, start-up 3.0s",
             AT + "CALL news_get_headlines {}",
             AT + "RESULT news_get_headlines error (0.2s) [failed]",
             AT + "DONE 9.0s: 5 tools from news,signals, start-up 3.0s",
             "an unrelated line"]
    first, second = activity.chat_calls(lines)
    assert (first["server"], first["tool"], first["seconds"]) == ("explain", "explain_move", 1.5)
    assert (second["server"], second["tool"], second["status"]) == ("news", "get_headlines", "error")


def test_bad_lines_in_the_page_log_are_skipped():
    good = '{"at": "2026-12-28T10:00:00", "server": "a", "tool": "b", "args": {}, "status": "failed", "seconds": 1}'
    (row,) = activity.page_calls(["not json", good])
    assert row["status"] == "error" and row["at"] == "2026-12-28 10:00:00"
