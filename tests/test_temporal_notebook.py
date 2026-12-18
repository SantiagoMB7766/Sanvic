"""Execute the checked-in synthetic evaluation notebook without Jupyter."""
import json
from pathlib import Path


def execute_notebook(filename, count):
    path = Path(__file__).resolve().parents[1] / "notebooks" / filename
    notebook = json.loads(path.read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4
    cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert len(cells) == count
    namespace = {"__name__": "__main__"}
    for index, cell in enumerate(cells):
        assert cell["execution_count"] is None
        assert cell["outputs"] == []
        # Only the version-controlled, reviewed synthetic notebook is executed.
        exec(compile("".join(cell["source"]), f"{path}:cell{index}", "exec"), namespace)
    return namespace


def test_temporal_evaluation_notebook():
    namespace = execute_notebook("01_temporal_evaluation.ipynb", 4)
    total = namespace["total"]
    assert total.counts.tp == total.counts.fp == total.counts.fn == total.counts.unknown == 1
    assert total.reviewed_observed_ns == 13_000_000_000
    assert total.counts.late_quantile_ns(95, include_missed=True) is None


def test_paired_temporal_notebook():
    import pytest

    lab = execute_notebook("02_paired_temporal.ipynb", 3)
    expected = {"velocity": (3, 0, 1), "head": (2, 1, 2), "agreement": (2, 0, 2)}
    assert lab["head"].size == 5763
    for mode, counts in expected.items():
        total, groups = lab["reports"][mode]
        assert set(groups) == {"a", "b", "c"}
        assert (total.counts.tp, total.counts.fp, total.counts.fn) == counts
        assert total.observed_ns == (3100000000 if mode == "agreement" else 4300000000)
        assert not lab["outputs"][mode]["lost"][1]
        run = lab["run"]
        rows = lab["cases"]["up"][1]
        assert not run("eof", rows[:10], mode)[1]
        delayed = tuple((t + (300000000 if i >= 8 else 0), s) for i, (t, s) in enumerate(rows))
        assert not run("gap", delayed, mode)[1]
        with pytest.raises(ValueError, match="unordered"):
            run("bad", rows[:2] + rows[1:], mode)
    assert not run("uncertain", rows, "velocity", epsilon=.1)[1]
