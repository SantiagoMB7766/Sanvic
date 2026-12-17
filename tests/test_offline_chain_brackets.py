import random
from math import nextafter
from fractions import Fraction

import pytest

from sanvic.offline_chain_brackets import ChainSample, conditional_brackets


def run(rows, **kw):
    return conditional_brackets(rows, **({'boundary_mm': 0, 'uncertainty_mm': 0,
                                          'max_gap_ns': 10, 'max_span_ns': 40} | kw))


def rows(values):
    return [ChainSample(i, i*10, v) for i, v in enumerate(values)]


def oracle(samples, boundary, extra, max_gap, max_span):
    def side(r):
        if r.coordinate_mm is None:
            return 0
        lo, hi = map(Fraction, r.coordinate_mm)
        return -1 if hi+Fraction(extra) < Fraction(boundary) else (
            1 if lo-Fraction(extra) > Fraction(boundary) else 0)
    expected = []
    for i, a in enumerate(samples):
        for j in range(i+1, len(samples)):
            b = samples[j]
            if side(a)*side(b) != -1:
                continue
            segment = samples[i:j+1]
            if any(r.coordinate_mm is None for r in segment):
                continue
            if any(y.index != x.index+1 or not 0 < y.timestamp_ns-x.timestamp_ns <= max_gap
                   for x, y in zip(segment, segment[1:])):
                continue
            if any(side(r) for r in segment[1:-1]):
                continue
            if b.timestamp_ns-a.timestamp_ns <= max_span:
                expected.append((a.index, b.index, side(b)))
    return sorted(expected)


def test_bidirectional_and_tightest():
    a = run(rows([(-4,-3),(-3,-2),(-1,1),(2,3),(3,4),(-4,-3)]))
    assert [(b.first_index,b.last_index,b.direction) for b in a] == [(1,3,1),(4,5,-1)]


@pytest.mark.parametrize('middle', [None])
def test_unknown_breaks(middle):
    assert not run(rows([(-3,-2),middle,(2,3)]))


@pytest.mark.parametrize('idx,ts', [(2,10),(1,11),(1,0)])
def test_gap_breaks(idx,ts):
    assert not run([ChainSample(0,0,(-3,-2)),ChainSample(idx,ts,(2,3))])


def test_strict_equality_and_span():
    assert not run(rows([(-2,-1),(1,2)]), uncertainty_mm=1)
    assert not run(rows([(-2,-1),(-1,1),(1,2)]), max_span_ns=19)
    assert len(run(rows([(-2,-1),(-1,1),(1,2)]), max_span_ns=20)) == 1


def test_exact_comparison_at_rounding_boundary():
    # Rounded addition would land exactly on the second observation and
    # incorrectly abstain; the exact threshold is strictly below it.
    v = nextafter(1., 2.)
    assert len(run(rows([(0.,0.),(v,v)]), boundary_mm=1., uncertainty_mm=3*2**-54)) == 1
    assert not run(rows([(0.,0.),(1.,1.)]), boundary_mm=1., uncertainty_mm=2**-54)


@pytest.mark.parametrize('values', [[(1,0)], [(float('nan'),1)], [(0,float('inf'))],
                                    [(False,1)], [(0,1e10)], [(0,)], [[0,1]]])
def test_bad_intervals(values):
    with pytest.raises(ValueError):
        run(rows(values))


@pytest.mark.parametrize('kw', [{'uncertainty_mm':-1},{'boundary_mm':float('nan')},
                                {'max_gap_ns':0},{'max_span_ns':True}])
def test_bad_parameters(kw):
    with pytest.raises(ValueError):
        run([], **kw)


@pytest.mark.parametrize('samples', [[ChainSample(0,0,(0,1)),ChainSample(0,10,(2,3))],
                                     [ChainSample(1,10,(0,1)),ChainSample(2,0,(2,3))],
                                     [ChainSample(True,0,(0,1))], [ChainSample(1,-1,(0,1))]])
def test_bad_order(samples):
    with pytest.raises(ValueError):
        run(samples)


def test_enumeration_oracle():
    rng = random.Random(20261217)
    for _ in range(600):
        samples = []
        index = t = 0
        for _ in range(rng.randint(2,20)):
            x = rng.randint(-10,10)/2
            v = None if rng.random()<.1 else (x,x+rng.randint(0,4)/2)
            samples.append(ChainSample(index,t,v))
            index += rng.choice([1,1,1,2]); t += rng.choice([0,5,10,15])
        boundary, extra = rng.choice([0,.1,2]),rng.choice([0,.25,1,2])
        gap,span = rng.choice([5,10,15]),rng.choice([10,20,40])
        expected = oracle(samples,boundary,extra,gap,span)
        actual = run(samples,boundary_mm=boundary,uncertainty_mm=extra,
                     max_gap_ns=gap,max_span_ns=span)
        assert [(a.first_index,a.last_index,a.direction) for a in actual] == expected
