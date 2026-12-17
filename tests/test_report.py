import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

from report import check_grounding

OUTPUTS = ['{"TCS.NS": 41.16}', '{"total_return_pct": -17.73}']


def test_correct_numbers_pass():
    assert check_grounding("TCS is 41.16% and the 95% figure; it fell 17.73%.", OUTPUTS) == (2, [])


def test_invented_number_is_flagged():
    assert check_grounding("Volatility is 25.5%", OUTPUTS) == (1, ["25.5%"])