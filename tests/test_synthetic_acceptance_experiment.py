import json
import runpy
from hashlib import sha256
from pathlib import Path

import pytest

from sanvic.temporal import Gap, Interval


MODULE = runpy.run_path(str(Path(__file__).resolve().parents[1] / "docs/experiments/048-synthetic-acceptance.py"))
AcceptanceDouble = MODULE["AcceptanceDouble"]
FrameRef = MODULE["FrameRef"]


def test_saturation_conserves_offers_and_owns_copied_bgr():
    lab = MODULE["saturation"]()
    assert lab.rows == {
        FrameRef("S", 0): "completed", FrameRef("S", 1): "replaced", FrameRef("S", 2): "failed",
        FrameRef("S", 3): "abstained", FrameRef("S", 4): "completed",
    }
    assert lab.started == [FrameRef("S", index) for index in (0, 2, 4)]
    expected = sha256(b"\x04" + bytes(230_399)).hexdigest()
    assert lab.publications == [
        (110, FrameRef("S", 0), "empty", None),
        (190, FrameRef("S", 4), "metadata", expected),
    ]
    assert lab.buffers.source[0] == 255
    assert lab.buffers.peak_owned == 2
    assert lab.buffers.owned == 0
    assert lab.buffers.reserved_bytes == 1_382_400
    report = json.loads(lab.report())
    assert report["rows"] == [[*ref, status] for ref, status in lab.rows.items()]
    assert report["publications"][-1][-1] == expected


def test_empty_result_clears_previous_result_without_manufacturing_an_event():
    lab = AcceptanceDouble("S")
    first = lab.offer(0)
    lab.complete(first, "metadata")
    assert lab.visible == first
    second = lab.offer(1)
    lab.complete(second, "empty")
    assert lab.visible is None
    assert [publication[2] for publication in lab.publications] == ["metadata", "empty"]


def test_pool_refuses_an_extra_buffer_and_can_reuse_a_released_slot():
    buffers = MODULE["Buffers"]()
    slots = [buffers.copy_loan() for _ in range(5)]
    assert buffers.owned == 5
    with pytest.raises(RuntimeError, match="buffer budget exhausted"):
        buffers.copy_loan()
    buffers.release(slots[0])
    assert buffers.copy_loan() == slots[0]
    for slot in slots:
        buffers.release(slot)
    assert buffers.owned == 0


def test_reset_rejects_late_callback_until_fresh_session_can_publish():
    lab = MODULE["reset"]()
    assert lab.rows == {
        FrameRef("A", 0): "invalidated", FrameRef("A", 1): "cancelled_pending",
        FrameRef("B", 0): "completed",
    }
    assert lab.late == [FrameRef("A", 0)]
    assert [(tick, ref, status) for tick, ref, status, _ in lab.publications] == [
        (70, FrameRef("B", 0), "metadata"),
    ]
    assert lab.close_trace == [(50, "cooperative"), (60, "collected")]
    assert lab.buffers.owned == 0
    lab.complete(FrameRef("A", 0), "metadata")
    assert lab.visible == FrameRef("B", 0)
    assert len(lab.publications) == 1


@pytest.mark.parametrize(
    ("collected", "phase", "last_step", "active_status", "owned"),
    [(True, "closed", "collected", "cancelled_active", 0),
     (False, "failed", "not_reaped", "cancelling", 1)],
)
def test_blocked_close_only_releases_active_after_confirmed_collection(
    collected, phase, last_step, active_status, owned
):
    lab = MODULE["blocked_close"](collected=collected)
    assert lab.phase == phase
    assert lab.close_trace == [
        (50, "cooperative"), (150, "terminate"), (400, "kill"), (650, last_step),
    ]
    assert lab.rows == {
        FrameRef("C", 0): active_status, FrameRef("C", 1): "cancelled_pending",
        FrameRef("C", 2): "rejected_closing",
    }
    assert not lab.publications
    assert lab.buffers.owned == owned
    if not collected:
        lab.complete(FrameRef("C", 0), "metadata")
        assert lab.buffers.owned == 1 and not lab.publications
        lab.advance(651, collected=True)
        assert lab.phase == "failed" and lab.buffers.owned == 0
        assert lab.close_trace[-1] == (651, "collected_late")
    with pytest.raises(RuntimeError, match="cannot replace"):
        lab.close(new_session="B")


def test_reset_does_not_admit_a_new_session_if_collection_is_late():
    lab = AcceptanceDouble("A")
    active = lab.offer(0)
    lab.close(new_session="B")
    lab.advance(599)
    lab.complete(active, "metadata")
    assert lab.session == "A" and lab.buffers.owned == 1 and not lab.publications
    lab.advance(601, collected=True)
    assert lab.phase == "failed" and lab.session == "A" and lab.buffers.owned == 0


def test_history_limit_refuses_an_extra_row_without_evicting_any():
    lab = AcceptanceDouble("A")
    for index in range(2_000):
        lab.offer(index, abstain=True)
    with pytest.raises(RuntimeError, match="history budget exhausted"):
        lab.offer(2_000)
    assert len(lab.rows) == 2_000
    assert lab.phase == "closing" and lab.close_reason == "history_budget"
    lab.advance(0, collected=True)
    assert len(lab.report()) <= 512 * 1_024
    assert lab.phase == "closed"


def test_temporal_oracle_preserves_gap_and_only_explicit_inference():
    old, new = MODULE["temporal_vector"]()
    assert (old.observations, old.ties) == (7, 1)
    assert old.intervals == (Interval(0, 235_000_000),)
    assert old.inference_intervals == (Interval(0, 40_000_000), Interval(95_000_000, 135_000_000))
    assert old.gaps == (
        Gap(235_000_000, 335_000_001, "capture_gap", False),
        Gap(335_000_001, None, "reset", True),
    )
    assert dict(old.status_counts) == {"observation": 4, "skipped": 1, "abstain": 1, "error": 1}
    assert (new.observations, new.covered_ns) == (1, 0)


def test_full_history_stays_within_python_budget():
    rows, peak = MODULE["history_vector"]()
    assert rows == 2_000
    assert 0 < peak <= 1_048_576
