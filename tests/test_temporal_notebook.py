"""Execute the checked-in synthetic evaluation notebook without Jupyter."""
import json
from pathlib import Path


def test_temporal_evaluation_notebook():
    path = Path(__file__).resolve().parents[1] / "notebooks" / "01_temporal_evaluation.ipynb"
    notebook = json.loads(path.read_text(encoding="utf-8"))
    assert notebook["nbformat"] == 4
    cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert len(cells) == 4
    namespace = {"__name__": "__main__"}
    for index, cell in enumerate(cells):
        assert cell["execution_count"] is None
        assert cell["outputs"] == []
        # Only the version-controlled, reviewed synthetic notebook is executed.
        exec(compile("".join(cell["source"]), f"{path}:cell{index}", "exec"), namespace)
    total = namespace["total"]
    assert total.counts.tp == total.counts.fp == total.counts.fn == total.counts.unknown == 1
    assert total.reviewed_observed_ns == 13_000_000_000
    assert total.counts.late_quantile_ns(95, include_missed=True) is None
