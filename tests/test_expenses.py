import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import expenses_server as e


def write(tmp_path, monkeypatch, lines):
    file = tmp_path / "expenses.csv"
    file.write_text("date,description,amount\n" + "\n".join(lines) + "\n")
    monkeypatch.setattr(e, "CSV_FILE", file)


def test_categories_use_whole_words():
    assert e.categorize("Swiggy order") == "Food delivery"
    assert e.categorize("Ola ride") == "Transport"
    assert e.categorize("Cola shop") == "Other"          # "ola" inside a word must not match
    assert e.categorize("Mystery vendor") == "Other"


def test_a_much_larger_payment_is_flagged_and_normal_ones_are_not():
    rows = [{"amount": -a, "category": "Shopping", "date": "d", "description": f"x{a}"}
            for a in [1000, 1100, 900, 1050, 950, 1000, 40000]]
    flagged = e.flag_unusual(rows, 3.5)
    assert [f["amount"] for f in flagged] == [40000]
    assert e.flag_unusual(rows[:5], 3.5) == []            # fewer than 6 payments: no judgement


def test_identical_payments_use_the_multiple_rule():
    rows = [{"amount": -a, "category": "Rent", "date": "d", "description": "rent"}
            for a in [20000] * 6 + [32000]]
    assert [f["amount"] for f in e.flag_unusual(rows, 3.5)] == [32000]


def test_monthly_summary_and_shares(tmp_path, monkeypatch):
    write(tmp_path, monkeypatch, [
        "2026-01-01,Salary,50000", "2026-01-03,House rent,-20000", "2026-01-10,Swiggy,-500",
        "2026-02-01,Salary,50000", "2026-02-03,House rent,-20000", "2026-02-10,Swiggy,-1500",
        "2026-02-28,Mystery,-500"])
    result = e.summarize_expenses("2026-02")
    assert result["total_spent"] == 22_000 and result["month_is_partial"] is False
    swiggy = next(c for c in result["categories"] if c["category"] == "Food delivery")
    assert swiggy["spent"] == 1500 and swiggy["earlier_monthly_average"] == 500
    assert result["other_share_pct"] == round(500 / 22000 * 100, 1)
    with pytest.raises(ValueError):
        e.summarize_expenses("2025-01")


def test_projection_treats_rent_as_already_paid(tmp_path, monkeypatch):
    write(tmp_path, monkeypatch, ["2026-01-01,Salary,50000", "2026-01-31,Swiggy,-100",
                                  "2026-02-03,House rent,-20000", "2026-02-10,Swiggy,-1000"])
    result = e.project_month_end("2026-02")
    assert result["complete"] is False and result["days_covered"] == 10
    assert result["projected_total"] == round(20000 + 1000 / 10 * 28, 2)
    assert e.project_month_end("2026-01")["complete"] is True


def test_bad_rows_are_reported_with_their_line(tmp_path, monkeypatch):
    write(tmp_path, monkeypatch, ["2026-01-01,Salary,notanumber"])
    with pytest.raises(ValueError, match="row 2"):
        e.load_transactions()


def test_sample_data_flags_the_planted_payments(monkeypatch):
    monkeypatch.setattr(e, "CSV_FILE", e.CSV_FILE.with_name("expenses.sample.csv"))
    flagged = {f["description"] for f in e.find_unusual_expenses()["unusual"]}
    assert {"Amazon electronics order", "Apollo Hospital bill"} <= flagged