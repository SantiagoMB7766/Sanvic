"""Generated clocks only: exact VFR rebase and ties-to-even parity."""

from fractions import Fraction
from itertools import combinations

import pytest

from tools.action_annot_pts import plan_segments


def reference_plan(ticks, unit, end):
    # Independent exhaustive enumeration of legal edges on small schedules.
    scale = unit * 10**9
    times = [round(t * scale) for t in ticks]
    duration = round(end * scale)
    if times[0] < 0 or not times[-1] < duration < 2**63 or any(
            a >= b for a, b in zip(times, times[1:])):
        raise ValueError('PTS ambiguos o fuera de rango')
    size = len(ticks)
    suffix = {size: []}
    for first in range(size - 1, -1, -1):
        if first > 4096 or (first and ticks[first] * scale % 2):
            continue
        for stop in range(first + 1, min(size, first + 256) + 1):
            if stop in suffix and all(
                round((ticks[i] - ticks[first]) * scale) == times[i] - times[first]
                for i in range(first, stop)
            ):
                # Largest feasible stop wins, as in the declared planning policy.
                suffix[first] = [(first, stop), *suffix[stop]]
    if 0 not in suffix:
        raise ValueError('No hay partición exacta dentro del perfil')
    segments = [dict(first=a, count=b-a, first_ns=str(times[a]), last_ns=str(times[b-1]))
                for a, b in suffix[0]]
    return dict(segments=segments,
                seams=[[a['last_ns'], b['first_ns']] for a, b in zip(segments, segments[1:])],
                prefix=['0', str(times[0])], tail=[str(times[-1]), str(duration)])


@pytest.mark.parametrize('unit', [Fraction(1, 600), Fraction(1, 90_000),
                                  Fraction(1, 2_000_000_000), Fraction(1, 127_000_000_000)])
def test_exact_rounding_against_enumerated_edges(unit):
    for size in range(1, 6):
        for ticks in combinations(range(-1, 9), size):
            ticks = list(ticks)
            end = ticks[-1] + 3
            try:
                expected = reference_plan(ticks, unit, end)
            except ValueError as exc:
                with pytest.raises(ValueError) as actual:
                    plan_segments(ticks, unit, end)
                assert str(actual.value) == str(exc)
            else:
                assert plan_segments(ticks, unit, end) == expected


@pytest.mark.parametrize('count', [140, 257, 4352])
def test_vfr_25_26_tick_schedule_conserves_each_frame_and_end(count):
    unit = Fraction(1, 600)
    ticks = [0]
    for i in range(count - 1):
        ticks.append(ticks[-1] + (26 if i % 2 else 25))
    end = ticks[-1] + 25
    plan = plan_segments(ticks, unit, end)
    times = [round(t * unit * 10**9) for t in ticks]
    assert [i for s in plan['segments'] for i in range(s['first'], s['first'] + s['count'])] == list(range(count))
    for segment in plan['segments']:
        first = segment['first']
        assert 0 <= first <= 4096 and 1 <= segment['count'] <= 256
        assert int(segment['first_ns']) == times[first]
        for i in range(first, first + segment['count']):
            assert round((ticks[i] - ticks[first]) * unit * 10**9) == times[i] - times[first]
    represented = sum(int(s['last_ns']) - int(s['first_ns']) for s in plan['segments'])
    withheld = sum(int(b) - int(a) for a, b in [plan['prefix'], *plan['seams'], plan['tail']])
    assert represented + withheld == round(end * unit * 10**9)


def test_exact_large_clock_and_legacy_numeric_route():
    unit = Fraction(1, 2_000_000_000)
    origin = 2**54 + 4
    ticks = [origin, origin + 3, origin + 6, origin + 9]
    assert plan_segments(ticks, unit, ticks[-1] + 3) == reference_plan(ticks, unit, ticks[-1] + 3)
    # Noncanonical numeric inputs retain the original arithmetic, not an int cast.
    for ticks, unit, end in [([0., 25., 50.], Fraction(1, 600), 75.),
                              ([0, 25, 50], 1/600, 75), ([0, 1, 2], 1, 3)]:
        assert plan_segments(ticks, unit, end) == reference_plan(ticks, unit, end)


def test_maximum_length_without_aligned_final_start_is_rejected():
    ticks = [0]
    for i in range(4351):
        ticks.append(ticks[-1] + (26 if i % 17 == 0 else 25))
    with pytest.raises(ValueError, match='No hay partición exacta dentro del perfil'):
        plan_segments(ticks, Fraction(1, 600), ticks[-1] + 25)
