from collections import Counter

import pytest

pytest.importorskip("fastapi")

from sanvic.local_ops import soak
from sanvic.local_ops.config import OperationError


def test_percentiles_can_report_an_unbounded_overflow():
    assert soak._percentiles(Counter()) == {"p50": None, "p95": None, "p99": None}
    assert soak._percentiles(Counter({3: 50, 7: 45, 10_001: 5})) == {
        "p50": 3, "p95": 7, "p99": None,
    }


def test_limits_reject_use_of_existing_state(tmp_path):
    with pytest.raises(OperationError, match="Presupuesto"):
        soak.measure(tmp_path, tmp_path, seconds=86_401, concurrency=2, profile="constant", max_mib=4)
    with pytest.raises(OperationError, match="Presupuesto"):
        soak.measure(tmp_path, tmp_path, seconds=10, concurrency=9, profile="constant", max_mib=4)
    (tmp_path / "existing").write_text("keep")
    with pytest.raises(OperationError, match="vacío"):
        soak.measure(tmp_path, tmp_path, seconds=10, concurrency=2, profile="variable", max_mib=4)
    assert (tmp_path / "existing").read_text() == "keep"
