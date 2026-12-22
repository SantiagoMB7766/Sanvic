"""Composition of the real producer, persistence and evaluation with invented scores."""

from dataclasses import replace

from sanvic.action_demo import BASE, SCORES, STEP, SYNTHETIC, Sample, deliver, digest
from sanvic.offline_action_comparison import ReferenceHits, compare_reference_outcomes
from sanvic.offline_action_evaluation import (
    ActionTrial, PredictedAction, ReferenceAction, evaluate_action_trials, partition_action_trial,
)
from sanvic.offline_action_negative import NegativeExposure, evaluate_negative_exposure
from sanvic.offline_action_support import ReferenceSupport, SupportCounts, summarize_reference_support
from sanvic.temporal import Interval, ObservationRef
from test_backend import _API, _REVIEW, _client

pytest_plugins = ("test_backend",)


def _pts(i):
    return BASE + i*STEP


def _span(first, end):
    return Interval(_pts(first), _pts(end))


def _scenario():
    scores = (SCORES[0], SCORES[0], None, SCORES[1], SCORES[1], None, SCORES[0], SCORES[0])
    clip = digest(["composition-fixture", BASE, STEP, scores])[:32]
    demo = replace(SYNTHETIC, clip=clip, context=digest(["composition-context", clip])[:32],
                   duration=_pts(10), model_hash=digest(["composition-scores", scores]))
    frames = tuple(Sample(ObservationRef(clip, _pts(i), i), value, _span(i-1, i) if i else None)
                   for i, value in enumerate(scores))
    after_cut = Sample(ObservationRef(clip, _pts(8), 8), None, None)
    return demo, (*frames, "cut", after_cut)


def test_composition_delivers_only_closed_actions_and_preserves_review(local):
    demo, stream = _scenario()
    base, headers = local
    settings = replace(base, action_contexts=((demo.clip, demo.context),))
    original = {}
    reviewed = {}
    for expected in (201, 200):
        with _client(settings) as api:
            sent = []

            def post(event):
                response = api.post(f"{_API}/action-events", json=event.model_dump(),
                                    headers=headers["ingest"])
                assert response.status_code == expected
                alert = response.json()
                assert alert["event"] == event.model_dump()
                sent.append(alert)
                return response.status_code

            evidence = deliver(stream, post, demo=demo)
            assert len(evidence) == 3 and len(sent) == 2
            assert [(r["action"], r["start_ns"], r["end_ns"], r["http"]) for r in evidence[:2]] == [
                ("lift", str(_pts(0)), str(_pts(2)), expected),
                ("place", str(_pts(3)), str(_pts(5)), expected),
            ]
            omitted = evidence[2]
            assert omitted["abstention"] == "cut" and omitted["end_ns"] is None
            assert omitted["frames"] == [6, 7, 7]
            assert "http" not in omitted

            path = f"{_API}/action-alerts"
            listing = api.get(path, headers=headers["reader"])
            assert listing.status_code == 200
            alerts = {item["alert_id"]: item for item in listing.json()["items"]}
            assert len(alerts) == 2 and alerts == {item["alert_id"]: item for item in sent}
            assert api.get(f"{_API}/alerts", headers=headers["reader"]).json()["items"] == []
            if expected == 201:
                original = alerts
                for alert_id, item in alerts.items():
                    assert item["revision"] == 0
                    response = api.post(f"{path}/{alert_id}/review", json=_REVIEW,
                                        headers=headers["reviewer"])
                    assert response.status_code == 200
                    reviewed[alert_id] = response.json()
                    assert reviewed[alert_id]["revision"] == 1
            else:
                assert alerts == reviewed
                assert {k: v["event"] for k, v in alerts.items()} == {k: v["event"] for k, v in original.items()}
            audit = api.get(f"{_API}/audit", headers=headers["admin"]).json()["items"]
            assert len(audit) == 2 and {row["alert_id"] for row in audit} == set(alerts)

    # Reference and observation cells are declared independently of API output.
    references = (ReferenceAction(0, _span(0, 2)), ReferenceAction(1, _span(3, 5)),
                  ReferenceAction(0, _span(6, 8)))
    predictions = tuple(
        PredictedAction(0 if e["action"] == "lift" else 1,
                        Interval(int(e["start_ns"]), int(e["end_ns"])), int(e["confirmation_ns"]))
        for e in sorted((item["event"] for item in reviewed.values()), key=lambda e: int(e["start_ns"]))
    )
    trial = ActionTrial(demo.clip, "generated", demo.duration, (_span(0, 9),),
                        (_span(0, 7),), references, predictions)
    cuts = {demo.clip: (_pts(8),)}
    blocks = partition_action_trial(trial, cuts[demo.clip])
    metrics, _ = evaluate_action_trials((block.trial for block in blocks), max_transition_gap_ns=STEP)
    assert (metrics.counts.tp, metrics.counts.fp, metrics.counts.fn, metrics.counts.unknown) == (2, 0, 1, 0)
    assert (metrics.transitions.tp, metrics.transitions.fn) == (1, 1)
    assert metrics.counts.delays_ns == (STEP, STEP)
    assert (metrics.reviewed_ns, metrics.observed_ns) == (9*STEP, 7*STEP)
    assert evaluate_negative_exposure(block.trial for block in blocks) == NegativeExposure(3*STEP, 2*STEP, 0, 0)
    support = summarize_reference_support((trial,), cuts_by_session=cuts,
                                          iou_numerator=1, iou_denominator=2)
    assert support.total == ReferenceSupport(SupportCounts(0, 0, 0, 0), SupportCounts(0, 1, 2*STEP, STEP),
                                             SupportCounts(2, 0, 4*STEP, 4*STEP))
    comparison = compare_reference_outcomes((replace(trial, predicted=()),), (trial,), cuts_by_session=cuts,
                                            iou_numerator=1, iou_denominator=2)
    assert comparison.total == ReferenceHits(0, 0, 2, 1)
