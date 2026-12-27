"""Compare the composed handoff/evaluator with the existing standalone math."""

import json

import pytest

from sanvic.compare_paired_objects import compare_paired_objects
from test_bottle_handoff import _args, generate
from tools import bottle_evaluation


def _evaluate_args(root, partition="validation"):
    return _args(root, "verify", partition)[1:-2] + [
        "--report", str(root / "evaluation"), "--seed", "31",
        "--resamples", "50", "--min-iou", ".4", "--score-threshold", ".4",
    ]


@pytest.mark.parametrize("partition", ["train", "validation"])
def test_composition_matches_direct_evaluation(tmp_path, partition):
    generate(tmp_path, partition)
    bottle_evaluation.main(_evaluate_args(tmp_path, partition))
    result = json.loads((tmp_path / "evaluation").read_text())
    with ((tmp_path / "prepared/manifest.jsonl").open("rb") as manifest,
          (tmp_path / "references").open("rb") as references,
          (tmp_path / "baseline").open("rb") as baseline,
          (tmp_path / "candidate").open("rb") as candidate):
        direct = compare_paired_objects(
            manifest, references, baseline, candidate, partition=partition,
            seed=31, resamples=50, min_iou=.4, score_threshold=.4,
            class_id=39, positive_support=True,
        )
    assert result["quality"] == direct
    assert result["evaluation_performed"] is True
    assert result["scored_streams_match_handoff"] is True
    assert result["handoff"]["evaluation_performed"] is False
    assert result["handoff"]["both_present"] == 3
    assert result["quality"]["admissions"]["both_present"] == 3
    assert result["parameters"] == dict(seed=31, resamples=50, min_iou=.4,
                                        score_threshold=.4, class_id=39)
    for name in ("rights_verified", "human_review_verified", "native_inference_verified",
                 "pixel_identity_verified", "group_independence_verified",
                 "representativeness_verified"):
        assert result[name] is False


@pytest.mark.parametrize("name", ["references", "baseline", "candidate",
                                  "prepared/manifest.jsonl"])
def test_valid_byte_substitution_after_handoff_is_rejected(tmp_path, monkeypatch, name):
    generate(tmp_path)
    real_verify = bottle_evaluation.verify

    def replace_after_verification(*args, **kwargs):
        result = real_verify(*args, **kwargs)
        path = tmp_path / name
        payload = path.read_bytes()
        path.write_bytes(payload.replace(b"\n", b" \n", 1))
        return result

    monkeypatch.setattr(bottle_evaluation, "verify", replace_after_verification)
    with pytest.raises(SystemExit) as failure:
        bottle_evaluation.main(_evaluate_args(tmp_path))
    assert failure.value.code == 1
    assert not (tmp_path / "evaluation").exists()


def test_bad_production_pin_never_publishes_scores(tmp_path, monkeypatch):
    generate(tmp_path)
    (tmp_path / "pins/baseline").write_text("f" * 64)

    def unexpected(*args, **kwargs):
        pytest.fail("Scoring must not follow failed verification")

    monkeypatch.setattr(bottle_evaluation, "compare_paired_objects", unexpected)
    with pytest.raises(SystemExit) as failure:
        bottle_evaluation.main(_evaluate_args(tmp_path))
    assert failure.value.code == 1
    assert not (tmp_path / "evaluation").exists()


def test_existing_report_untouched_before_verification(tmp_path, monkeypatch):
    (tmp_path / "evaluation").write_bytes(b"existing")

    def unexpected(*args, **kwargs):
        pytest.fail("Must not verify when output already exists")

    monkeypatch.setattr(bottle_evaluation, "verify", unexpected)
    with pytest.raises(SystemExit) as failure:
        bottle_evaluation.main(_evaluate_args(tmp_path))
    assert failure.value.code == 1
    assert (tmp_path / "evaluation").read_bytes() == b"existing"


def test_verified_handoff_optional_instance_diagnostic(tmp_path):
    generate(tmp_path)
    bottle_evaluation.main(_evaluate_args(tmp_path) + ["--instance-support"])
    result = json.loads((tmp_path / "evaluation").read_text())
    diagnostic = result["quality"]["instance_support"]
    assert result["scored_streams_match_handoff"] is True
    assert diagnostic["overall"]["common_observed_reference_instances"] == (
        result["quality"]["positive_reference_support"]["overall"]["reference_instances"]
    )
    assert sum(diagnostic["overall"]["transitions"]["omitted"].values()) == 0
    assert all(row["omitted"] == 0 for row in diagnostic["overall"]["transitions"].values())


def test_verified_handoff_denominator_support(tmp_path):
    generate(tmp_path)
    bottle_evaluation.main(_evaluate_args(tmp_path) + ["--denominator-support"])
    result = json.loads((tmp_path / "evaluation").read_text())
    support = result["quality"]["denominator_support"]
    assert support["full_agenda"] == support["common_export_keys"]
    assert support["full_agenda"]["group_count"] == result["handoff"]["groups"]
