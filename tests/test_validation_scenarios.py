import hashlib
import struct

import numpy as np
import pytest

from sanvic.presence import PresenceEvaluator
from sanvic.validation_scenarios import (
    ValidationCase,
    contrast_ids,
    validate_partition_manifest,
    validation_cases,
    validation_frames,
)


def test_corpus_is_grouped_before_results_with_predeclared_test_contrast():
    cases = validation_cases()
    assert len(cases) == 30
    assert len(contrast_ids()) == 6
    fit = {c.group_id for c in cases if c.partition == "validation"}
    test = {c.group_id for c in cases if c.partition == "test"}
    assert fit.isdisjoint(test) and len(fit) == len(test) == 3
    assert contrast_ids() <= {c.session_id for c in cases if c.partition == "test"}
    assert [c.session_id for c in cases] == sorted({c.session_id for c in cases})


@pytest.mark.parametrize(
    "group,pattern", [(-1, "single"), (6, "single"), (True, "single"), (0, "unknown")]
)
def test_invalid_case(group, pattern):
    with pytest.raises(ValueError):
        ValidationCase(group, pattern)


def row(session="a", group="group-a", partition="validation", digest="a" * 64):
    return {
        "session_id": session,
        "group_id": group,
        "partition": partition,
        "stream_sha256": digest,
    }


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [row(), row()],
        [row(), row("b", partition="test", digest="b" * 64)],
        [row(), row("b", group="other", partition="test")],
        [row(partition=[])],
        [row(partition="train")],
        [row(digest="xyz")],
        [{"session_id": "a"}],
        [row(session="../private")],
    ],
)
def test_partition_manifest_rejects_leakage_duplicates_and_bad_schema(rows):
    with pytest.raises(ValueError):
        validate_partition_manifest(rows)


def test_partition_manifest_accepts_disjoint_groups_and_distinct_content():
    result = validate_partition_manifest([row(), row("b", "group-b", "test", "b" * 64)])
    assert result["cases"] == {"validation": 1, "test": 1}
    assert result["byte_identical_streams"] is False


@pytest.mark.parametrize(
    "pattern,expected",
    [("negative", 0), ("distractor", 0), ("single", 1), ("repeat", 2), ("gap", 2)],
)
def test_rendered_cases_have_expected_annotated_fragments_and_no_shared_frames(
    pattern, expected
):
    case = ValidationCase(3, pattern)
    evaluator = PresenceEvaluator(max_gap_seconds=1)
    previous = None
    for i, (now, frame) in enumerate(validation_frames(case)):
        assert frame.shape == (640, 640, 3) and frame.dtype == np.uint8
        if previous is not None:
            assert now > previous
        previous = now
        evaluator.update(i, now, bool(case.reference(i)), False)
        if i == 0:
            frame[:] = 0
        elif i == 1:
            assert frame.max() > 0
    assert i == 99
    evaluator.finish()
    summary = evaluator.summary()
    assert summary["presence_runs"] == expected
    assert summary["observation_gaps"] == int(pattern == "gap")
    assert (
        summary["left_censored_runs"]
        == summary["right_censored_runs"]
        == int(pattern == "gap")
    )


def test_different_group_negative_streams_are_not_renamed_identical_bytes():
    hashes = []
    for group in (0, 3):
        digest = hashlib.sha256()
        for now, frame in validation_frames(ValidationCase(group, "negative")):
            digest.update(struct.pack("!d", now))
            digest.update(memoryview(frame))
        hashes.append(digest.hexdigest())
    assert hashes[0] != hashes[1]
