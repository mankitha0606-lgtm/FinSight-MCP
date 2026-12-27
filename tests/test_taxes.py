import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import tax_server as t


def lot(gain, term):
    return {"gain": gain, "term": term}


def test_twelve_month_boundary():
    assert not t.is_long_term(date(2024, 8, 10), date(2025, 8, 10))   # exactly 12 months: short
    assert t.is_long_term(date(2024, 8, 10), date(2025, 8, 11))       # one day more: long
    assert not t.is_long_term(date(2024, 2, 29), date(2025, 2, 28))   # leap-day purchase
    assert t.is_long_term(date(2024, 2, 29), date(2025, 3, 1))


def test_financial_year_labels():
    assert t.financial_year(date(2026, 3, 31)) == "2025-26"
    assert t.financial_year(date(2026, 4, 1)) == "2026-27"


def test_exemption_and_rates():
    r = t.tax_for_year([lot(175_000, "long"), lot(10_000, "short")])
    assert r["long_term_exemption_used"] == 125_000 and r["long_term_taxable"] == 50_000
    assert r["tax_before_cess"] == 8_250 and r["indicative_tax"] == 8_580


def test_short_term_loss_offsets_long_term_gain():
    r = t.tax_for_year([lot(-20_000, "short"), lot(200_000, "long")])
    assert r["long_term_after_setoff"] == 180_000 and r["short_term_taxable"] == 0
    assert r["short_term_loss_carry_forward"] == 0


def test_long_term_loss_cannot_offset_short_term_gain():
    r = t.tax_for_year([lot(24_000, "short"), lot(-60_000, "long")])
    assert r["short_term_taxable"] == 24_000 and r["tax_before_cess"] == 4_800
    assert r["long_term_loss_carry_forward"] == 60_000


def test_leftover_short_term_loss_is_carried_forward():
    r = t.tax_for_year([lot(-50_000, "short"), lot(20_000, "long")])
    assert r["long_term_after_setoff"] == 0 and r["short_term_loss_carry_forward"] == 30_000


def trade(day, ticker, side, qty, price):
    return {"date": date.fromisoformat(day), "ticker": ticker, "side": side, "quantity": qty, "price": price}


def test_fifo_uses_the_oldest_purchase_first():
    lots = t.match_fifo([trade("2024-08-01", "A", "BUY", 10, 100), trade("2024-09-01", "A", "BUY", 10, 200),
                         trade("2025-10-01", "A", "SELL", 15, 300)])
    assert [(l["buy_date"], l["quantity"], l["gain"]) for l in lots] == [
        ("2024-08-01", 10, 2000.0), ("2024-09-01", 5, 500.0)]


def test_selling_more_than_held_is_rejected():
    with pytest.raises(ValueError):
        t.match_fifo([trade("2024-08-01", "A", "BUY", 1, 100), trade("2025-01-01", "A", "SELL", 2, 100)])


def test_old_sales_and_old_purchases_are_not_supported():
    with pytest.raises(ValueError):
        t.match_fifo([trade("2023-08-01", "A", "BUY", 1, 100), trade("2024-07-01", "A", "SELL", 1, 100)])
    with pytest.raises(ValueError):
        t.match_fifo([trade("2017-08-01", "A", "BUY", 1, 100), trade("2025-01-01", "A", "SELL", 1, 100)])


def test_sample_trades_give_the_hand_worked_figures(monkeypatch):
    monkeypatch.setattr(t, "TRADES_FILE", t.TRADES_FILE.with_name("trades.sample.csv"))
    result = t.summarize_capital_gains()
    by_year = {y["financial_year"]: y for y in result["financial_years"]}
    assert by_year["2024-25"]["indicative_tax"] == 0
    assert by_year["2025-26"]["indicative_tax"] == 8_580
    assert by_year["2026-27"]["indicative_tax"] == 4_992
    assert by_year["2026-27"]["long_term_loss_carry_forward"] == 60_000
    assert "Verify" in result["rules_note"]
    with pytest.raises(ValueError):
        t.summarize_capital_gains("2019-20")