from dataclasses import replace

import numpy as np
import pytest

from sanvic.action_demo import DemoFixture, deliver
from sanvic.offline_action_evaluation import ReferenceAction, evaluate_action_trial
from sanvic.offline_action_negative import evaluate_negative_exposure
from sanvic.offline_action_segments import OriginalTimeline, SegmentMap
from sanvic.temporal import Interval
from test_backend import _API, _REVIEW, _client
from tools import action_dino_lab as lab
from tools.accel_reference import Frozen
from tools.accel_trace import AttemptManifest, Comparison, Segment, evaluate_dev, evaluate_lab, ledger_seal, project

pytest_plugins = ("test_backend",)

RUN = "c"*64
BASE = 2**53+1
PTS = (0, 40, 101, 190, 245, 346, 455, 521)


def _segment(k, *, closed=True, break_at=None, absolute=False, local_origin=0):
    session = str(k)*32
    deltas = tuple(x*1_000_000 for x in PTS)
    pts = tuple(local_origin+t for t in deltas)
    original = tuple(t+BASE+600_000_000*k for t in deltas)
    mapping = SegmentMap(session, "a"*64, str(k)*64, "take", "group", "dev", k*8, original, pts)
    frame_pts = original if absolute else pts
    index_base = mapping.first_index if absolute else 0
    frames = [dict(index=index_base+i, pts=str(t),
                   edge="start" if not i else "cut" if i == break_at else "covered", status="ok")
              for i, t in enumerate(frame_pts)]
    # Deterministic mathematical inputs, no model files or pixels.
    # Two contiguous slices of the same original; the last has a 1 ns tail.
    end = (original[0]+600_000_000 if k == 0 else original[-1]+1) if absolute else None
    clip = dict(session=session, duration=str(end if absolute else local_origin+600_000_000), frames=frames)
    head = np.zeros((6, 3))
    head[0] = [4, 0, -4]
    rows = lab.predict(clip, lambda f: np.array([-1. if closed and f["index"] == index_base+7 else 1.]), head)
    return Segment(mapping, session, tuple(f["edge"] for f in frames), ("ok",)*8, tuple(rows), end)


def _inputs(*blocks):
    pts = tuple(t for b in blocks for t in b.mapping.original_pts_ns)
    reviewed = tuple(Interval(b.mapping.original_pts_ns[0], b.mapping.original_pts_ns[-1]) for b in blocks)
    source = OriginalTimeline("a"*64, "take", "group", "dev", pts, pts[-1]+1, reviewed)
    ref = (ReferenceAction(0, Interval(pts[4], pts[7])),)
    args = dict(source=source, segments=blocks, run=RUN, attempt="first", reference=ref)
    return dict(**args, expected=ledger_seal(**args), permitted=lambda *_: True)


def test_native_scores_to_review_restart_and_absolute_exposure(local):
    first, second = _segment(0), _segment(1, closed=False)
    result = project(**_inputs(first, second))
    assert result.decisions == {"warmup": 8, "lift": 7, "background": 1}
    assert result.abstentions == {"stream_end": 1}
    trial = result.trial
    assert trial.predicted[0].confirmation_ns == BASE+455_000_000
    assert trial.predicted[0].span == trial.reference[0].span
    report = evaluate_action_trial(trial)
    assert (report.counts.tp, report.counts.fp, report.counts.fn) == (1, 0, 0)
    assert report.observed_ns == 2*276_000_000
    assert report.reviewed_ns == 2*521_000_000
    assert evaluate_negative_exposure([trial]).reviewed_negative_ns == 766_000_000

    profile = DemoFixture(first.session, "b"*32, 600_000_000, lab.PROFILE, "d"*64, "e"*64)
    settings, headers = local
    settings = replace(settings, action_contexts=((profile.clip, profile.context),))
    path = f"{_API}/action-alerts"
    with _client(settings) as api:
        def send(event):
            return api.post(f"{_API}/action-events", headers=headers["ingest"],
                            json=event.model_dump()).status_code

        one, = deliver(result.streams[0], send, demo=profile)
        assert one["http"] == 201 and one["frames"] == [4, 6, 6]
        item, = api.get(path, headers=headers["reader"]).json()["items"]
        response = api.post(f"{path}/{item['alert_id']}/review", json=_REVIEW, headers=headers["reviewer"])
        assert response.status_code == 200
    with _client(settings) as api:
        retry, = deliver(result.streams[0], send, demo=profile)
        assert retry == dict(one, http=200)
        assert api.get(path, headers=headers["reader"]).json()["items"] == [response.json()]


def test_cut_after_confirmation_is_not_a_closure_or_negative():
    result = project(**_inputs(_segment(0, break_at=7)))
    assert result.abstentions == {"cut": 1}
    assert not result.trial.predicted
    assert evaluate_action_trial(result.trial).counts.fn == 1
    assert evaluate_negative_exposure([result.trial]).false_alerts == 0


@pytest.mark.parametrize("bad", ["score", "clock", "warmup", "eof", "label", "confirmation", "omitted"])
def test_resealed_but_incoherent_ledger_rejected(bad):
    block = _segment(0)
    rows = block.rows
    if bad == "score":
        rows[4]["scores"][0] = True
    elif bad == "clock":
        rows[1]["pts"] = "1"
    elif bad == "warmup":
        rows[0]["scores"] = [0., 0., 1.]
    elif bad == "eof":
        rows[-1]["eof"] = False
    elif bad == "label":
        rows[7]["decision"] = "absent"
    elif bad == "confirmation":
        rows[7]["result"]["run"]["action"]["confirmation"]["frame_index"] = 5
    else:
        block = replace(block, rows=rows[1:])
    with pytest.raises(ValueError):
        project(**_inputs(block))


def test_authority_and_attempt_are_not_inferred_from_matching_rows():
    args = _inputs(_segment(0))
    with pytest.raises(ValueError, match="ledger"):
        project(**(args | {"attempt": "retry"}))
    grants = iter((True, False))
    with pytest.raises(PermissionError):
        project(**(args | {"permitted": lambda *_: next(grants)}))


def test_one_candidate_one_group_independent_grant_and_predeclared_cuts():
    segments = (_segment(0), _segment(1))
    args = _inputs(*segments)
    frozen = Frozen(args["source"], tuple(b.mapping for b in segments), args["reference"], "f"*64)
    plan = Comparison(RUN, "first", args["expected"], frozen.seal, (), 1, 2, 0)
    allowed = plan.seal

    def evaluate(current):
        return evaluate_lab(frozen, segments, current, authorized=lambda key: key == allowed)

    summary = evaluate(plan)
    assert summary["scope"] == "local-lab"
    assert summary["groups"] == 1 and summary["negative"].false_alerts == 1
    assert summary["report"].counts.tp == summary["report"].counts.fp == 1
    with pytest.raises(PermissionError):
        evaluate(replace(plan, iou_denominator=3))
    crossing = replace(plan, cuts_ns=(BASE+346_000_000,))
    allowed = crossing.seal
    with pytest.raises(ValueError, match="adjudication"):
        evaluate(crossing)


@pytest.mark.parametrize("cut", [None, 7])
def test_absolute_ledger_matches_local_trial_with_global_refs_and_eof(cut):
    local = (_segment(0, closed=False), _segment(1, break_at=cut))
    historical = tuple(_segment(i, closed=i == 1, break_at=cut if i == 1 else None, absolute=True)
                       for i in range(2))
    before = project(**_inputs(*local))
    args = _inputs(*historical)
    after = project(**args)
    assert after.trial == before.trial
    assert after.decisions == before.decisions
    assert after.abstentions == before.abstentions
    assert after.seal != before.seal
    samples = [entry for entry in after.streams[1] if not isinstance(entry, str)]
    assert samples[0].ref.frame_index == historical[1].mapping.first_index+4
    assert samples[0].ref.timestamp_ns == historical[1].mapping.original_pts_ns[4]
    with pytest.raises(ValueError, match="ledger"):
        project(**(args | {"expected": before.seal}))


def test_historical_ledger_rejects_mixed_clocks_and_invalid_end():
    first, second = _segment(0, absolute=True), _segment(1, absolute=True)
    with pytest.raises(ValueError, match="Mixed"):
        project(**_inputs(first, _segment(1)))
    with pytest.raises(ValueError, match="endpoint"):
        project(**_inputs(first, replace(second, historical_end_ns=second.mapping.original_pts_ns[-1])))


def test_historical_ledger_checks_nested_refs_at_original_precision():
    first, second = _segment(0, absolute=True), _segment(1, absolute=True)
    confirmation = second.rows[7]["result"]["run"]["action"]["confirmation"]
    confirmation["timestamp_ns"] = str(int(confirmation["timestamp_ns"])+1)
    with pytest.raises(ValueError, match="native row"):
        project(**_inputs(first, second))


@pytest.mark.parametrize("delta", [1, -1])
def test_absolute_seam_rejected_even_with_new_seal(delta):
    second = _segment(1, absolute=True)
    first = replace(_segment(0, absolute=True), historical_end_ns=second.mapping.original_pts_ns[0]+delta)
    assert first.mapping.original_pts_ns[-1] < first.historical_end_ns
    with pytest.raises(ValueError, match="endpoint"):
        project(**_inputs(first, second))


def test_order_before_replay_with_a_resealed_permutation():
    first, second = (_segment(i, absolute=True) for i in range(2))
    args = _inputs(first, second)
    args["segments"] = (second, first)
    args["expected"] = ledger_seal(args["source"], args["segments"], run=RUN,
                                   attempt="first", reference=args["reference"])
    with pytest.raises(ValueError, match="order"):
        project(**args)


@pytest.mark.parametrize("origin", [17_000_003, 2**53+3])
def test_local_nonzero_origin_preserves_original_trial(origin):
    local = _inputs(*(_segment(i, local_origin=origin) for i in range(2)))
    absolute = _inputs(*(_segment(i, absolute=True) for i in range(2)))
    trial = project(**local).trial
    assert trial == project(**absolute).trial
    assert trial.predicted[0].confirmation_ns == BASE+455_000_000


@pytest.mark.parametrize("case", [
    "exact", "overlap", "short", "last", "local", "wrong_manifest", "wrong_attempt",
    "wrong_original", "wrong_run", "wrong_ledger", "absent", "denied", "withdrawn", "float",
])
def test_historical_comparison_requires_three_matching_clocks(case):
    first, second = (_segment(i, absolute=case != "local") for i in range(2))
    seam = second.mapping.original_pts_ns[0]
    duration = second.mapping.original_pts_ns[-1]+11
    if case != "local":
        first = replace(first, historical_end_ns=seam+int(case == "overlap")-int(case == "short"))
        second = replace(second, historical_end_ns=duration-int(case == "last"))
    segments = (first, second)
    args = _inputs(*segments)
    source = replace(args["source"], duration_ns=duration)
    frozen = Frozen(source, (first.mapping, second.mapping), args["reference"], "f"*64)
    ledger = ledger_seal(source, segments, run=RUN, attempt="first", reference=frozen.reference)
    plan = Comparison(RUN, "first", ledger, frozen.seal, (), 1, 2, 0)
    record = AttemptManifest(source.sha256, RUN, "first", ledger, (seam, duration))
    if case == "wrong_manifest":
        record = replace(record, ends_ns=(seam-1, duration))
    elif case == "float":
        # A representable float may compare equal to an integer.
        record = replace(record, ends_ns=(seam, float(duration)))
    elif case.startswith("wrong_"):
        field = "original_sha256" if case == "wrong_original" else case.removeprefix("wrong_")
        record = replace(record, **{field: "d"*64})

    resolved = False

    def resolve(key):
        nonlocal resolved
        assert case != "denied" and key == plan.seal
        resolved = True
        return None if case == "absent" else record

    def authorized(key):
        return key == plan.seal and case != "denied" and not (case == "withdrawn" and resolved)

    def evaluate():
        return evaluate_dev(frozen, segments, plan, authorized=authorized, resolve=resolve)

    if case == "exact":
        assert seam > 2**53
        result = evaluate()
        assert result["scope"] == "dev-single-review" and result["seal"] == plan.seal
        assert result["report"].counts.tp == 1
        with pytest.raises(ValueError, match="Local"):
            evaluate_lab(frozen, segments, plan, authorized=authorized)
    elif case in ("denied", "withdrawn"):
        with pytest.raises(PermissionError):
            evaluate()
    else:
        with pytest.raises(ValueError, match="absolute|endpoint"):
            evaluate()
    if case in ("overlap", "short", "last"):
        with pytest.raises(ValueError, match="endpoint"):
            project(**(args | {"source": source, "expected": ledger}))
