"""Execute only the version-controlled synthetic VALIDATION object notebook."""

import json
from pathlib import Path

import pytest


def test_grouped_object_comparison_notebook():
    path = Path(__file__).resolve().parents[1] / "notebooks" / "03_grouped_object_comparison.ipynb"
    notebook = json.loads(path.read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4
    cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert len(cells) == 3
    lab = {"__name__": "__main__"}
    for index, cell in enumerate(cells):
        assert cell["execution_count"] is None
        assert cell["outputs"] == []
        exec(compile("".join(cell["source"]), f"{path}:cell{index}", "exec"), lab)

    different, matched = lab["different"], lab["matched"]
    for report in (different, matched):
        assert report["partition"] == "validation"
        assert not report["rights_verified"]
        assert not report["human_review_verified"]
        assert not report["representativeness_verified"]
        statistics = report["statistics"]
        assert not statistics["group_independence_verified"]
        assert statistics["group_count"] == 3
        base, candidate = statistics["baseline"], statistics["candidate"]
        assert (base["true_positives"], base["false_positives"], base["false_negatives"]) == (10, 1, 2)
        assert (candidate["true_positives"], candidate["false_positives"], candidate["false_negatives"]) == (10, 0, 2)
        assert statistics["delta"]["recall"] == 0
        assert statistics["leave_one_group_out"]["easy"]["recall"] == 1
        assert statistics["leave_one_group_out"]["hard"]["recall"] == pytest.approx(-.2)
        recall = statistics["bootstrap"]["metrics"]["recall"]
        assert recall["defined"] + recall["undefined"] == 400
        assert recall["undefined"] > 0 and recall["percentile_95"] is None

    admissions = different["admissions"]
    assert (admissions["reference_frames"], admissions["baseline_present"],
            admissions["candidate_present"]) == (14, 13, 13)
    assert (admissions["both_present"], admissions["baseline_only"],
            admissions["candidate_only"], admissions["neither_present"]) == (12, 1, 1, 0)
    assert not admissions["identical_exported_frame_keys"]
    assert matched["admissions"]["identical_exported_frame_keys"]
    assert different["statistics"] == matched["statistics"]
    assert different["group_coverage"]["easy"]["candidate_missing"] == 1
    assert matched["group_coverage"]["easy"]["candidate_missing"] == 0
    assert lab["incomplete_rejected"]
