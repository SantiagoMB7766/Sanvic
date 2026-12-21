from hashlib import sha256
from io import BytesIO
from itertools import product
import json

import pytest

from sanvic.negative_group_support import compare_negative_groups


def _jsonl(rows):
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


def _session(name, group, frames, partition="validation"):
    return dict(kind="session", session_id=name, group_id=group, frame_count=frames,
                partition=partition, video_sha256=sha256(name.encode()).hexdigest())


def _inventory(*sessions):
    return _jsonl([dict(kind="corpus_manifest", schema_version=1), *sessions,
                   dict(kind="end", sessions=len(sessions))])


def _frame(session, index, classes=(), score=None):
    objects = [dict(class_id=c, box=[.1, .2, .5, .6]) for c in classes]
    if score is not None:
        for obj in objects:
            obj["score"] = score
    return dict(kind="frame", session_id=session, frame_index=index, objects=objects)


def _dataset(rows, role="reference", floor=.1):
    header = dict(kind="manifest", schema_version=1, role=role)
    if role == "predictions":
        header["score_floor"] = floor
    return _jsonl([header, *rows, dict(kind="end", records=len(rows))])


def _compare(m, r, a, b, **kwargs):
    return compare_negative_groups(*(BytesIO(x) for x in (m, r, a, b)),
                                   partition=kwargs.pop("partition", "validation"),
                                   class_id=kwargs.pop("class_id", 39),
                                   score_threshold=kwargs.pop("score_threshold", .4), **kwargs)


def test_all_nine_states_and_reference_support():
    states = ("omitted", "clear", "alarm")
    pairs = list(product(states, repeat=2))
    refs = [_frame("a", i, (41,) if i % 2 else ()) for i in range(9)]
    refs.append(_frame("b", 0, (39,)))
    outputs = [[], []]
    for i, pair in enumerate(pairs):
        for arm, state in enumerate(pair):
            if state == "alarm":
                outputs[arm].append(_frame("a", i, (39, 39), .4))
            elif state == "clear":
                outputs[arm].append(_frame("a", i, (39,), .39))
    # A target-positive frame must not contribute to negative statistics.
    outputs[0].append(_frame("b", 0, (39,), .9))
    m = _inventory(_session("a", "g", 9), _session("b", "h", 1))
    r, a, b = _dataset(refs), *(_dataset(rows, "predictions") for rows in outputs)
    report = _compare(m, r, a, b)
    total = report["overall"]
    assert report["reference_frames"] == 10 and report["positive_frames"] == 1
    assert (report["negative_groups"], report["common_observed_groups"]) == (1, 1)
    assert total["negative_frames"] == 9
    assert (total["reference_no_boxes"], total["reference_other_boxes"]) == (5, 4)
    assert all(total["paired_states"][a][b] == 1 for a, b in pairs)
    for arm in ("baseline", "candidate"):
        assert total[arm] == dict(omitted=3, clear=3, alarm_frames=3, alarm_boxes=6,
                                  coverage=6/9, alarm_rate_observed=.5,
                                  alarm_rate_bounds=[3/9, 6/9])
    assert total["common_observed"] == dict(frames=4, baseline_alarm_frames=2,
                                            candidate_alarm_frames=2, alarm_rate_delta=0.)
    assert report["groups"]["h"]["baseline"]["alarm_rate_bounds"] is None
    assert report["groups"]["h"]["candidate"]["coverage"] is None
    assert report["groups"]["h"]["common_observed"]["alarm_rate_delta"] is None
    for name, raw in (("manifest", m), ("reference", r), ("baseline_prediction", a),
                      ("candidate_prediction", b)):
        assert report[name + "_sha256"] == sha256(raw).hexdigest()


def test_common_observed_delta_not_confounded_by_different_coverage():
    m = _inventory(_session("a", "g", 2), _session("b", "g", 1), _session("c", "h", 1))
    r = _dataset([_frame("a", 0), _frame("a", 1), _frame("b", 0), _frame("c", 0)])
    a = _dataset([_frame("a", 0, (39,), .8), _frame("a", 1, (41,), .9)], "predictions")
    b = _dataset([_frame("a", 0, (), .8), _frame("b", 0, (39,), .8)], "predictions")
    report = _compare(m, r, a, b)
    total = report["overall"]
    assert total["common_observed"]["alarm_rate_delta"] == -1.
    assert total["baseline"]["alarm_rate_observed"] == total["candidate"]["alarm_rate_observed"] == .5
    assert total["baseline"]["alarm_rate_bounds"] == [.25, .75]
    assert report["groups"]["g"]["negative_frames"] == 3
    assert report["groups"]["h"]["candidate"]["alarm_rate_bounds"] == [0., 1.]
    assert report["groups"]["h"]["candidate"]["alarm_rate_observed"] is None


@pytest.mark.parametrize("kind", ["test", "mixed", "duplicate", "budget", "missing", "extra_ref",
                                  "extra_pred", "bad_footer", "floor", "bool_class", "bool_score"])
def test_reject_invalid_agendas_or_profiles(kind):
    sessions = [_session("a", "g", 1)]
    refs = [_frame("a", 0)]
    preds = []
    floor = .1
    kwargs = {}
    if kind == "test":
        kwargs["partition"] = "test"
    elif kind == "mixed":
        sessions.append(_session("b", "h", 1, "train"))
    elif kind == "duplicate":
        sessions.append(dict(sessions[0], session_id="b"))
    elif kind == "budget":
        sessions[0]["frame_count"] = 100001
    elif kind == "missing":
        refs = []
    elif kind == "extra_ref":
        refs.append(_frame("a", 1))
    elif kind == "extra_pred":
        preds.append(_frame("a", 1, (), .8))
    elif kind == "floor":
        floor = .5
    elif kind == "bool_class":
        kwargs["class_id"] = True
    elif kind == "bool_score":
        kwargs["score_threshold"] = True
    m, r, a = _inventory(*sessions), _dataset(refs), _dataset(preds, "predictions", floor)
    b = _dataset([], "predictions")
    if kind == "bad_footer":
        b += b"\n"
    with pytest.raises(ValueError):
        _compare(m, r, a, b, **kwargs)


def test_manifest_partition_rejected_before_reference_read():
    m = BytesIO(_inventory(_session("a", "g", 1, "test")))
    r = BytesIO(b"not authorized")
    with pytest.raises(ValueError, match="DEV partition"):
        compare_negative_groups(m, r, BytesIO(), BytesIO(), partition="validation",
                                class_id=39, score_threshold=.4)
    assert r.tell() == 0
