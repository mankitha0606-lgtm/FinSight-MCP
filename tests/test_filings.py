import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import filings_server as f

PAGES = [
    "Cover page. Annual report. " * 5,
    "Risk factors: currency fluctuations may reduce our revenue and margins. " * 3,
    "Our employees are located in many countries and attrition is monitored. " * 3,
    "Dividends were declared during the year by the board of directors. " * 3,
]


def test_chunks_keep_page_numbers():
    pages = {c["page"] for c in f.make_chunks(PAGES)}
    assert pages == {1, 2, 3, 4}


def test_search_finds_the_right_page_first():
    best, score = f.rank("currency risk", f.make_chunks(PAGES), 3)[0]
    assert best["page"] == 2 and score > 0


def test_no_match_returns_nothing():
    assert f.rank("zebra", f.make_chunks(PAGES), 3) == []


def test_only_files_in_the_folder_can_be_opened(tmp_path, monkeypatch):
    (tmp_path / "a.pdf").write_bytes(b"x")
    (tmp_path / "b.pdf").write_bytes(b"x")
    monkeypatch.setattr(f, "FILINGS_DIR", tmp_path)
    assert f.resolve("a.pdf").name == "a.pdf"
    with pytest.raises(ValueError):
        f.resolve("..\\secret.txt")
    with pytest.raises(ValueError):
        f.resolve(None)  # two files, so the caller must say which