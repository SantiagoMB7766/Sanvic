"""Independent replay of the experimental #288 DINO output, not inference."""

from dataclasses import asdict, dataclass
import json
from math import isclose
import re

from .action_producer import ActionCandidate, ActionProducer
from .offline_action_evaluation import ActionTrial, PredictedAction, ReferenceAction
from .offline_action_time import ActionTimeSettings
from .temporal import MAX_NS, Interval, ObservationRef

# Frozen experimental recipe, not an operational default or a new wire contract.
_PROFILE = ActionTimeSettings(2, 0.70, 0.20, 200_000_000, 2, 250_000_000)
_WINDOW = 5


def _ns(value: object) -> int:
    if type(value) is not str or re.fullmatch(r'0|[1-9][0-9]{0,18}', value) is None:
        raise ValueError('Noncanonical ns')
    n = int(value)
    if n > MAX_NS:
        raise ValueError('Timestamp outside int64')
    return n


def _same(actual: object, expected: object) -> None:
    # JSON comparison preserves the distinction between true and 1.
    if json.dumps(actual, sort_keys=True, allow_nan=False) != json.dumps(expected, sort_keys=True, allow_nan=False):
        raise ValueError('Prediction record differs from causal replay')


def _record(result) -> dict | None:
    if result is None:
        return None
    row = asdict(result)
    for ref in (row['run']['action']['first'], row['run']['action']['confirmation'], row['run']['last']):
        ref['timestamp_ns'] = str(ref['timestamp_ns'])
    row.pop('interval', None)
    row['end_ns'] = str(result.interval.end_ns) if isinstance(result, ActionCandidate) else None
    return row


@dataclass(frozen=True, slots=True)
class DinoReplay:
    clip: str
    group: str
    duration_ns: int
    observed: tuple[Interval, ...]
    predicted: tuple[PredictedAction, ...]
    abstentions: int

    def trial(self, reviewed: tuple[Interval, ...], reference: tuple[ReferenceAction, ...]) -> ActionTrial:
        """References are supplied only after prediction seal verification."""
        if any(type(r) is not ReferenceAction or r.label not in (0, 1) for r in reference):
            raise ValueError('Expected lift/place references')
        return ActionTrial(self.clip, self.group, self.duration_ns, reviewed, self.observed, reference, self.predicted)


def replay_dino_clip(clip: dict, rows: list[dict]) -> DinoReplay:
    """Replay a validated test manifest and sealed per-PTS rows from #288.

    Caller verifies authorization, source/manifest/head/blind hashes and the
    externally dated seal first. Never pass training data or reference labels.
    Independent physical cuts remain external; model abstention is a coverage
    loss, not a cut of the reference timeline. No frame or model is opened.
    """
    if (type(clip) is not dict or set(clip) != set('clip session group split permit duration frames'.split())
            or clip['split'] != 'test' or clip['permit'] != 'approved:test'
            or any(type(clip[k]) is not str or re.fullmatch(r'[a-z0-9]{1,32}', clip[k]) is None
                   for k in ('clip', 'session', 'group'))):
        raise ValueError('Expected blind test clip')
    observed, predicted, abstentions = _replay_rows(clip, rows)
    return DinoReplay(clip['clip'], clip['group'], _ns(clip['duration']), observed, predicted, abstentions)


def _replay_rows(
    clip: dict, rows: list[dict],
) -> tuple[tuple[Interval, ...], tuple[PredictedAction, ...], int]:
    """Internal causal calculation after admission. No split conversion or reference labels."""
    duration = _ns(clip['duration'])
    frames = clip['frames']
    if (type(frames) is not list or not 1 <= len(frames) <= 256 or type(rows) is not list
            or len(rows) != len(frames) + 1):
        raise ValueError('Missing or excess prediction rows')
    gate = ActionProducer(_PROFILE, duration)
    observed: list[Interval] = []
    predicted: list[PredictedAction] = []
    previous = admitted = None
    history = block = abstentions = 0

    def collect(result) -> dict | None:
        nonlocal abstentions
        if isinstance(result, ActionCandidate):
            predicted.append(PredictedAction(result.run.action.label, result.interval,
                                             result.run.action.confirmation.timestamp_ns))
        elif result is not None:
            abstentions += 1
        return _record(result)

    for frame, row in zip(frames, rows[:-1]):
        if type(frame) is not dict or type(row) is not dict:
            raise ValueError('Invalid frame or prediction row')
        valid = frame.get('status') == 'ok'
        keys = 'index pts edge status sha256 height width' if valid else 'index pts edge status'
        if set(frame) != set(keys.split()):
            raise ValueError('Unexpected blind frame fields')
        ref = ObservationRef(clip['session'], _ns(frame['pts']), frame['index'])
        if (ref.timestamp_ns >= duration or (previous is not None and
                (ref.timestamp_ns <= previous.timestamp_ns or ref.frame_index <= previous.frame_index))):
            raise ValueError('Invalid frame chronology')
        edge = frame['edge']
        if edge not in (('start',) if previous is None else ('covered', 'cut', 'reset', 'uncovered')):
            raise ValueError('Invalid reader edge')
        if edge == 'covered':
            if ref.frame_index != previous.frame_index + 1:
                edge = 'frame_omitted'
            elif ref.timestamp_ns - previous.timestamp_ns > _PROFILE.max_gap_ns:
                edge = 'gap'
            else:
                edge = None
        expected = dict(index=ref.frame_index, pts=frame['pts'], boundary=edge)
        if edge and previous is not None:
            expected['interrupted'] = collect(gate.interrupt(edge if edge in ('cut', 'reset') else 'absent'))
            history, admitted = 0, None
            block += 1
        previous = ref
        expected['block'] = block
        if not valid:
            decision = frame['status']
            if decision not in ('absent', 'ambiguous', 'occlusion', 'error'):
                raise ValueError('Invalid reader status')
        else:
            history = min(history + 1, _WINDOW)
            if history < _WINDOW:
                expected['decision'] = 'warmup'
                _same(row, expected)
                continue
            scores = row.get('scores')
            if (type(scores) is not list or len(scores) != 3
                    or any(type(p) not in (int, float) or not 0 <= p <= 1 for p in scores)
                    or not isclose(sum(scores), 1., rel_tol=0., abs_tol=1e-12)):
                raise ValueError('Invalid three-class scores')
            expected['scores'] = scores
            best = max(range(3), key=scores.__getitem__)
            second = max(p for i, p in enumerate(scores) if i != best)
            if scores[best] >= _PROFILE.min_score and scores[best] - second >= _PROFILE.min_margin:
                expected['decision'] = ('lift', 'place', 'background')[best]
                cell = Interval(admitted.timestamp_ns, ref.timestamp_ns) if admitted is not None else None
                if cell is not None:
                    observed.append(cell)
                expected['result'] = collect(gate.update(ref, None if best == 2 else tuple(scores[:2]),
                                                         previous_cell=cell))
                admitted = ref
                _same(row, expected)
                continue
            decision = 'ambiguous'
        expected['decision'] = decision
        expected['result'] = collect(gate.interrupt(decision))
        history, admitted = 0, None
        block += 1
        _same(row, expected)
    _same(rows[-1], {'eof': collect(gate.finish())})
    return tuple(observed), tuple(predicted), abstentions
