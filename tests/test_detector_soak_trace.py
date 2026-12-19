"""Generated checks for conservative clock alignment and unchanged soak output."""

import pytest

from tools.detector_soak_trace import align_intervals, performance_coverage


def sample(start, end, status=0):
    return dict(collect_start_ns=start, collect_end_ns=end, collect_status=status)


def block(start, end):
    return dict(block=0, start_ns=start, end_ns=end)


def test_only_wholly_contained_intervals_and_no_double_count():
    samples = [sample(0, 2), sample(10, 12), sample(20, 22), sample(30, 32)]
    result = align_intervals([block(5, 25)], samples)[0]
    assert result["interval_sample_indices"] == [2]
    assert result["bracket_coverage_ns"] == 12
    result = align_intervals([block(0, 32)], samples)[0]
    assert result["interval_sample_indices"] == [1, 2, 3]
    assert result["bracket_coverage_ns"] == 32


def test_failed_collection_excludes_both_neighbor_intervals():
    samples = [sample(0, 1), sample(10, 11, 5), sample(20, 21), sample(30, 31)]
    result = align_intervals([block(0, 31)], samples)[0]
    assert result["interval_sample_indices"] == [3]
    assert result["bracket_coverage_ns"] == 11


@pytest.mark.parametrize("samples", [
    [sample(2, 1)], [sample(3, 5), sample(4, 6)],
    [sample(10, 11), sample(0, 1)],
])
def test_bad_clock_rejected(samples):
    with pytest.raises(ValueError):
        align_intervals([block(0, 10)], samples)


def test_missing_samples_and_boundary():
    assert align_intervals([block(0, 10)], [])[0]["bracket_coverage_ns"] == 0
    assert align_intervals([block(1, 11)], [sample(0, 1), sample(10, 11)])[0][
        "interval_sample_indices"] == []
    with pytest.raises(ValueError):
        align_intervals([block(0, 0)], [])
    with pytest.raises(ValueError):
        align_intervals([block(0, 5), block(4, 8)], [])


def test_performance_must_be_inside_block_and_valid():
    samples = [sample(0, 1), sample(10, 11), sample(20, 21), sample(30, 31)]
    for row, value in zip(samples, [100.0, None, 130.0, 100.0]):
        row["values"] = {"processor_performance_pct": value}
    aligned = align_intervals([block(0, 11), block(12, 31)], samples)
    assert performance_coverage(aligned, samples) == [0, 1]


def test_observer_clock_and_output_identity():
    from tools.detector_soak import run_soak

    class EmptyDetector:
        def detect(self, frame):
            return ()

        def metadata(self):
            return {"model_id": "empty"}

    def memory():
        return {"status": "available"}

    seen = []
    baseline = run_soak(EmptyDetector(), memory, blocks=2, cycles=1)
    observed = run_soak(EmptyDetector(), memory, blocks=2, cycles=1,
                        block_observer=lambda i, a, b: seen.append((i, a, b)))
    assert len(seen) == 2 and seen[0][2] <= seen[1][1]
    for (index, start, end), row in zip(seen, observed["blocks"]):
        assert index == row["block"] and end - start == row["wall_ns"]
    for report in (baseline, observed):
        for row in report["blocks"]:
            for key in ("wall_ns", "cpu_ns", "inference_wall_seconds"):
                del row[key]
    assert observed == baseline
