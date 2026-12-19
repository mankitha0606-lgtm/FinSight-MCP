import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

from report import check_grounding, cause_phrases, check_pages, check_quotes, check_symbols

NUMBERS = ['{"TCS.NS": 41.16}', '{"total_return_pct": -17.73}']
FILING = ['{"results": [{"page": 317, "excerpt": "Year ended 2026 2025 margins 0.44% 0.43% '
          'Total 13,008. The Group primarily holds derivative financial instruments."}]}']


def test_correct_numbers_pass():
    assert check_grounding("TCS is 41.16% and the 95% figure; it fell 17.73%.", NUMBERS) == (2, [])


def test_invented_number_is_flagged():
    assert check_grounding("Volatility is 25.5%", NUMBERS) == (1, ["25.5%"])


def test_rounding_is_allowed():
    assert check_grounding("TCS is 41.2%", NUMBERS) == (1, [])


def test_numbers_written_inside_text_count_as_evidence():
    assert check_grounding("The impact was 0.44% and 0.43%.", FILING) == (2, [])


def test_rupee_amounts_are_checked():
    checked, unmatched = check_grounding("Exposure of ₹24-27 crores", FILING)
    assert unmatched == ["24", "27"]
    assert check_grounding("Total of ₹13,008 crores", FILING) == (1, [])


def test_quotes_must_appear_in_evidence():
    real = 'It says "The Group primarily holds derivative financial instruments" here.'
    fake = 'It says "The Company is exposed to foreign exchange risk through sales" here.'
    assert check_quotes(real, FILING) == (1, [])
    assert check_quotes(fake, FILING)[1] != []


def test_cited_pages_must_appear_in_evidence():
    assert check_pages("See page 317.", FILING) == (1, [])
    assert check_pages("Page 317 and pages 335/366", FILING) == (3, [335, 366])


def test_currency_symbol_must_appear_in_evidence():
    assert check_symbols("Assets of $50,691 crore", FILING) == ["$"]
    assert check_symbols("Assets of 50,691 crore", FILING) == []


def test_cause_wording_is_flagged():
    text = "No headlines, suggesting the move was driven by the market."
    assert cause_phrases(text) == ["driven by", "suggesting"]
    assert cause_phrases("No news, which implies a sector move.") == ["implies"]
    assert cause_phrases("INFY fell 3.12% and peers fell 2.71%.") == []

def test_run_checks_collects_everything():
    from report import run_checks
    c = run_checks("The stock looks attractive at 25.5%.", NUMBERS)
    assert c["figures_unmatched"] == ["25.5%"] and c["verdict_words"] == ["attractive"]