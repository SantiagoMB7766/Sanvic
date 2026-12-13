from copy import deepcopy

import pytest

from sanvic.offline_action_dino_evaluation import replay_dino_clip
from sanvic.offline_action_evaluation import (
    ReferenceAction, evaluate_action_trials, partition_action_trial,
)
from sanvic.offline_action_negative import evaluate_negative_exposure
from sanvic.temporal import Interval

BASE = 2**53 + 1
STEP = 200_000_000


def pts(index):
    return BASE + index * STEP


def fixture():
    # Four warmup PTS; lift closes at background; place confirms then loses support.
    frames = [dict(index=i, pts=str(pts(i)), edge='start' if i == 0 else 'covered',
                   status='ok', sha256='a'*64, height=64, width=64) for i in range(10)]
    frames[9] = dict(index=9, pts=str(pts(9)), edge='covered', status='occlusion')
    clip = dict(clip='clip', session='session', group='group', split='test', permit='approved:test',
                duration=str(pts(10)), frames=frames)
    rows = [dict(index=i, pts=str(pts(i)), boundary='start' if i == 0 else None,
                 block=0, decision='warmup') for i in range(4)]

    def ref(i):
        return dict(session_id='session', timestamp_ns=str(pts(i)), frame_index=i)

    def run(label, start, last, reason):
        return dict(action=dict(label=label, first=ref(start), confirmation=ref(start+1)),
                    last=ref(last), observations=last-start+1, reason=reason)

    for i, decision, scores in ((4, 'lift', [.9, .05, .05]), (5, 'lift', [.9, .05, .05]),
                                (6, 'background', [.05, .05, .9]), (7, 'place', [.05, .9, .05]),
                                (8, 'place', [.05, .9, .05])):
        result = dict(block_index=0, run=run(0, 4, 5, 'uncertain'), end_ns=str(pts(6))) if i == 6 else None
        rows.append(dict(index=i, pts=str(pts(i)), boundary=None, block=0, decision=decision,
                         scores=scores, result=result))
    rows.append(dict(index=9, pts=str(pts(9)), boundary=None, block=0, decision='occlusion',
                     result=dict(block_index=0, run=run(1, 7, 8, 'stream_end'),
                                 reason='occlusion', end_ns=None)))
    rows.append({'eof': None})
    return clip, rows


def test_replay_preserves_warmup_and_omissions():
    clip, rows = fixture()
    replay = replay_dino_clip(clip, rows)
    assert replay.abstentions == 1
    assert len(replay.predicted) == 1
    assert replay.predicted[0].span == Interval(pts(4), pts(6))
    assert replay.observed == tuple(Interval(pts(i), pts(i+1)) for i in range(4, 8))
    trial = replay.trial((Interval(pts(0), pts(10)),),
                         (ReferenceAction(0, Interval(pts(4), pts(6))),
                          ReferenceAction(1, Interval(pts(7), pts(9)))))
    blocks = partition_action_trial(trial, ())
    report, _ = evaluate_action_trials(b.trial for b in blocks)
    assert (report.counts.tp, report.counts.fn, report.counts.fp) == (1, 1, 0)
    assert report.reviewed_ns == 10*STEP and report.observed_ns == 4*STEP
    neg = evaluate_negative_exposure(b.trial for b in blocks)
    assert neg.reviewed_negative_ns == 6*STEP and neg.observed_negative_ns == STEP


@pytest.mark.parametrize('change', ['missing', 'pts', 'block', 'decision', 'end', 'eof', 'score', 'bool', 'target'])
def test_reject_tampered_output_or_label_leak(change):
    clip, rows = fixture()
    if change == 'missing':
        rows.pop(4)
    elif change == 'pts':
        rows[5]['pts'] = str(pts(5)+1)
    elif change == 'block':
        rows[5]['block'] = 1
    elif change == 'decision':
        rows[4]['decision'] = 'place'
    elif change == 'end':
        rows[6]['result']['end_ns'] = str(pts(6)+1)
    elif change == 'eof':
        rows[-1]['eof'] = deepcopy(rows[9]['result'])
    elif change == 'score':
        rows[5]['scores'] = [.9, .9, .05]
    elif change == 'bool':
        rows[0]['block'] = False
    else:
        clip['frames'][0]['target'] = 'idle'
    with pytest.raises(ValueError):
        replay_dino_clip(clip, rows)


def test_independent_cut_not_inferred_from_abstention():
    clip, rows = fixture()
    replay = replay_dino_clip(clip, rows)
    trial = replay.trial((Interval(pts(0), pts(10)),),
                         (ReferenceAction(1, Interval(pts(7), pts(10))),))
    # An externally adjudicated physical cut crossing a reference must not erase the FN.
    with pytest.raises(ValueError, match='Reference index 0 crosses cut'):
        partition_action_trial(trial, (pts(9),))
