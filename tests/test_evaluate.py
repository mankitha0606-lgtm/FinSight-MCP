import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "finsight_mcp"))

import evaluate

RESULTS = [("explain_check_return_claim", {}, '{"actual_return_pct": -29.41, "verdict": "not consistent"}')]


def test_a_clean_answer_scores_no_flags():
    score = evaluate.score_case("explain_check_return_claim", "The return was -29.41%.", RESULTS)
    assert score["right_tool_called"] and score["flags"] == 0 and score["figures_checked"] == 1


def test_wrong_tool_and_flags_are_counted():
    score = evaluate.score_case("portfolio_get_risk", "It fell 31.5%, so it looks attractive.", RESULTS)
    assert not score["right_tool_called"]
    assert score["figures_unmatched"] == ["31.5%"] and score["flags"] == 2  # a number and a verdict word


def test_every_case_names_a_tool():
    assert len(evaluate.CASES) == 11 and all(tool for _, _, tool in evaluate.CASES)


def test_earlier_runs_are_removed_but_the_new_one_and_other_files_stay(tmp_path):
    for name in ["eval_old.md", "eval_old.json", "eval_NEW.md", "notes.txt"]:
        (tmp_path / name).write_text("x")
    (tmp_path / "run_old").mkdir()
    (tmp_path / "run_old" / "a.md").write_text("x")
    (tmp_path / "run_NEW").mkdir()
    assert evaluate.clear_previous(tmp_path, "NEW") == 3
    left = sorted(p.name for p in tmp_path.iterdir())
    assert left == ["eval_NEW.md", "notes.txt", "run_NEW"]


def test_labels_are_made_safe_for_file_names():
    assert evaluate.clean_label("round1_before-fixes") == "round1_before-fixes"
    assert evaluate.clean_label("../x y/z") == "xyz"