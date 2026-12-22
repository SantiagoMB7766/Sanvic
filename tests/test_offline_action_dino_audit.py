from copy import deepcopy

import pytest

from sanvic.offline_action_dino_audit import audit_dino_clip
from sanvic.offline_action_dino_evaluation import replay_dino_clip


BASE = 2**53 + 17
STEP = 200_000_000


def pts(index):
    return str(BASE + index*STEP)


def ref(index):
    return dict(session_id='session', timestamp_ns=pts(index), frame_index=index)


def result(label, start, last, block, *, end=None, reason='stream_end', censor=None):
    row = dict(block_index=block, run=dict(action=dict(label=label, first=ref(start),
               confirmation=ref(start+1)), last=ref(last), observations=last-start+1, reason=reason),
               end_ns=pts(end) if end is not None else None)
    if censor is not None:
        row['reason'] = censor
    return row


def fixture():
    frames, rows = [], []

    def add(i, block, decision, *, status='ok', scores=None, record=None, edge=None, interrupted=None):
        frame = dict(index=i, pts=pts(i), edge=edge or ('start' if i == 0 else 'covered'), status=status)
        if status == 'ok':
            frame.update(sha256='a'*64, height=64, width=64)
        frames.append(frame)
        row = dict(index=i, pts=pts(i), boundary=edge or ('start' if i == 0 else None),
                   block=block, decision=decision)
        if edge:
            row['interrupted'] = interrupted
        if scores is not None:
            row['scores'] = scores
        if decision != 'warmup':
            row['result'] = record
        rows.append(row)

    for i in range(4):
        add(i, 0, 'warmup')
    for i in (4, 5):
        add(i, 0, 'lift', scores=[.9, .05, .05])
    add(6, 0, 'ambiguous', scores=[.4, .3, .3], record=result(0, 4, 5, 0, censor='ambiguous'))
    for i in range(7, 11):
        add(i, 1, 'warmup')
    for i in (11, 12):
        add(i, 1, 'place', scores=[.05, .9, .05])
    add(13, 1, 'background', scores=[.05, .05, .9], record=result(1, 11, 12, 1, end=13, reason='uncertain'))
    for i, status in enumerate(('ambiguous', 'absent', 'occlusion', 'error'), 14):
        add(i, i-13, status, status=status)
    for i in range(18, 22):
        add(i, 5, 'warmup')
    for i in (22, 23):
        add(i, 5, 'place', scores=[.05, .9, .05])
    add(24, 6, 'warmup', edge='cut', interrupted=result(1, 22, 23, 5, censor='cut'))
    for i in range(25, 28):
        add(i, 6, 'warmup')
    for i in (28, 29):
        add(i, 6, 'lift', scores=[.9, .05, .05])
    add(30, 6, 'ambiguous', status='ambiguous', record=result(0, 28, 29, 6, censor='ambiguous'))
    for i in range(31, 35):
        add(i, 7, 'warmup')
    for i in (35, 36):
        add(i, 7, 'lift', scores=[.9, .05, .05])
    rows.append({'eof': result(0, 35, 36, 7, censor='stream_end')})
    return (dict(clip='clip', session='session', group='group', split='test', permit='approved:test',
                 duration=pts(37), frames=frames), rows)


def test_audit_separates_scores_reader_warmup_and_episode_triggers():
    clip, rows = fixture()
    original = deepcopy((clip, rows))
    audit = audit_dino_clip(clip, rows)
    assert audit.replay == replay_dino_clip(clip, rows)
    assert (clip, rows) == original
    assert audit.frame_rows == 37
    assert audit.frame_decisions == dict(lift=6, place=4, background=1, warmup=20,
                                         score_ambiguous=1, reader_absent=1, reader_ambiguous=2,
                                         reader_occlusion=1, reader_error=1)
    assert audit.admitted_frames == 11 and audit.scored_frames == 12
    assert audit.boundaries == {'cut': 1}
    assert audit.censored_by_reason == {'ambiguous': 2, 'cut': 1, 'stream_end': 1}
    assert audit.censored_by_trigger == {'score_ambiguous': 1, 'reader_ambiguous': 1,
                                         'boundary_cut': 1, 'eof': 1}
    assert audit.replay.abstentions == 4 and len(audit.replay.predicted) == 1
    assert len(audit.replay.observed) == 6 and audit.observed_ns == 6*STEP


def test_only_warmup_has_no_score_denominator_or_episodes():
    clip, rows = fixture()
    clip['frames'] = clip['frames'][:3]
    clip['duration'] = pts(3)
    rows = rows[:3] + [{'eof': None}]
    audit = audit_dino_clip(clip, rows)
    assert audit.frame_rows == audit.frame_decisions['warmup'] == 3
    assert audit.scored_frames == audit.admitted_frames == audit.observed_ns == 0
    assert not audit.boundaries and not audit.censored_by_reason and not audit.censored_by_trigger


@pytest.mark.parametrize('change', ['decision', 'scores', 'interruption', 'eof', 'split'])
def test_audit_rejects_tampered_replay_before_counting(change):
    clip, rows = fixture()
    if change == 'decision':
        rows[6]['decision'] = 'background'
    elif change == 'scores':
        rows[6]['scores'] = [.9, .05, .05]
    elif change == 'interruption':
        rows[24]['interrupted']['reason'] = 'reset'
    elif change == 'eof':
        rows[-1]['eof'] = None
    else:
        clip['split'] = 'train'
    with pytest.raises(ValueError):
        audit_dino_clip(clip, rows)


@pytest.mark.parametrize('edge,boundary,index,when,censor', [
    ('covered', 'frame_omitted', 8, 8, 'absent'),
    ('covered', 'gap', 6, 8, 'absent'),
    ('uncovered', 'uncovered', 6, 6, 'absent'),
    ('reset', 'reset', 6, 6, 'reset'),
])
def test_boundary_and_reader_error_do_not_invent_frames_or_double_count(edge, boundary, index, when, censor):
    clip, rows = fixture()
    clip['frames'] = clip['frames'][:6] + [dict(index=index, pts=pts(when), edge=edge, status='error')]
    clip['duration'] = pts(10)
    rows = rows[:6] + [dict(index=index, pts=pts(when), boundary=boundary,
                            block=1, decision='error', interrupted=result(0, 4, 5, 0, censor=censor),
                            result=None), {'eof': None}]
    audit = audit_dino_clip(clip, rows)
    assert audit.frame_rows == 7 and audit.frame_decisions['reader_error'] == 1
    assert audit.scored_frames == audit.admitted_frames == 2
    assert audit.boundaries == {boundary: 1}
    assert audit.censored_by_reason == {censor: 1}
    assert audit.censored_by_trigger == {'boundary_' + boundary: 1}
    assert audit.replay.abstentions == 1 and not audit.replay.predicted
    assert audit.observed_ns == STEP
