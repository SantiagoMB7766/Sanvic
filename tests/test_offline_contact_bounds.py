"""Finite-set oracles and exact grouped radius counts."""

from itertools import product
from random import Random

import pytest

from sanvic.offline_contact_bounds import (
    ContactBound, RadiusProfile, ReferenceError, bound_contact_error, summarize_contact_bounds,
)
from sanvic.offline_contact_error import ContactMaskError


def directed(a, b):
    return max(min(max(abs(x-u), abs(y-v)) for u, v in b) for x, y in a)


def test_exhaustive_finite_sets_and_asymmetry():
    points = tuple(product(range(2), repeat=2))
    sets = [tuple(p for p, bit in zip(points, bits, strict=True) if bit)
            for bits in product(range(2), repeat=4) if any(bits)]
    distances = {(a, b): directed(a, b) for a, b in product(sets, repeat=2)}
    for p, r, t in product(sets, repeat=3):
        a, b = distances[p, r], distances[r, p]
        u, v = distances[r, t], distances[t, r]
        truth = max(distances[p, t], distances[t, p])
        result = bound_contact_error(ContactMaskError('compared', a, b), ReferenceError(u, v))
        assert result.lower_px <= truth <= result.upper_px
        h, e = max(a, b), max(u, v)
        assert max(0, h-e) <= result.lower_px <= result.upper_px <= h+e


def test_directional_bounds_can_be_strictly_tighter():
    got = bound_contact_error(ContactMaskError('compared', 10, 2), ReferenceError(1, 4))
    assert got == ContactBound('bounded', 6, 11)
    got = bound_contact_error(ContactMaskError('compared', 2, 10), ReferenceError(1, 4))
    assert got == ContactBound('bounded', 9, 14)


def test_zero_uncertainty_and_no_unjustified_clipping():
    assert bound_contact_error(ContactMaskError('compared', 4, 2), ReferenceError(0, 0)) == ContactBound('bounded', 4, 4)
    assert bound_contact_error(ContactMaskError('compared', 4095, 0), ReferenceError(4095, 0)) == ContactBound('bounded', 4095, 8190)


@pytest.mark.parametrize('status', ['missing_prediction', 'empty_prediction'])
def test_omissions_are_preserved(status):
    for reference in (None, ReferenceError(0, 0)):
        assert bound_contact_error(ContactMaskError(status), reference) == ContactBound(status)


def test_unknown_reference_does_not_imply_zero_error():
    assert bound_contact_error(ContactMaskError('compared', 0, 0), None) == ContactBound('unbounded_reference')


@pytest.mark.parametrize('a,b', [(True, 1), (-1, 0), (0, 4096), (0, None), (1.0, 2)])
def test_invalid_reference(a, b):
    with pytest.raises(ValueError):
        ReferenceError(a, b)


@pytest.mark.parametrize('status,a,b', [('bounded', None, 2), ('bounded', 2, 1),
    ('bounded', 0, 8191), ('bounded', False, 2), ('unknown', None, None),
    ('missing_prediction', 0, 0), ('unbounded_reference', 0, None)])
def test_invalid_bound(status, a, b):
    with pytest.raises(ValueError):
        ContactBound(status, a, b)


def direct_profile(bounds):
    bounded = [x for x in bounds if x.status == 'bounded']
    within = tuple(sum(x.upper_px <= r for x in bounded) for r in range(33))
    outside = tuple(sum(x.lower_px > r for x in bounded) for r in range(33))
    unknown = tuple(sum(x.lower_px <= r < x.upper_px for x in bounded) for r in range(33))
    return RadiusProfile(len(bounds), sum(x.status == 'missing_prediction' for x in bounds),
                         sum(x.status == 'empty_prediction' for x in bounds),
                         sum(x.status == 'unbounded_reference' for x in bounds), within, outside, unknown)


def test_random_profile_matches_direct_counts_and_conserves_denominators():
    rng = Random(52)
    rows = [('only-missing', ContactBound('missing_prediction')),
            ('edges', ContactBound('bounded', 32, 33)), ('edges', ContactBound('bounded', 33, 8190))]
    for _ in range(2000):
        group = str(rng.randrange(12))
        status = rng.randrange(5)
        lo, hi = sorted((rng.randrange(65), rng.randrange(65)))
        bound = ContactBound('bounded', lo, hi) if status < 2 else ContactBound(
            ['missing_prediction', 'empty_prediction', 'unbounded_reference'][status-2])
        rows.append((group, bound))
    total, groups = summarize_contact_bounds(iter(rows))
    assert total == direct_profile([b for _, b in rows])
    for group, profile in groups.items():
        assert profile == direct_profile([b for g, b in rows if g == group])
    for profile in [total, *groups.values()]:
        for a, b, c in zip(profile.within, profile.outside, profile.indeterminate, strict=True):
            assert a+b+c+profile.missing+profile.empty+profile.unbounded_reference == profile.references
        assert tuple(sorted(profile.within)) == profile.within
        assert tuple(sorted(profile.outside, reverse=True)) == profile.outside


@pytest.mark.parametrize('rows', [[], [('', ContactBound('empty_prediction'))], [('g', None)]])
def test_invalid_profile(rows):
    with pytest.raises(ValueError):
        summarize_contact_bounds(rows)


def test_random_finite_sets_with_larger_distances():
    rng = Random(53)
    for _ in range(1000):
        p, r, t = ({(rng.randrange(64), rng.randrange(64)) for _ in range(rng.randrange(1, 12))}
                   for _ in range(3))
        a, b = directed(p, r), directed(r, p)
        u, v = directed(r, t), directed(t, r)
        result = bound_contact_error(ContactMaskError('compared', a, b), ReferenceError(u, v))
        truth = max(directed(p, t), directed(t, p))
        assert result.lower_px <= truth <= result.upper_px
        assert max(0, max(a, b)-max(u, v)) <= result.lower_px
        assert result.upper_px <= max(a, b)+max(u, v)


def test_existing_mask_comparator_and_profile_compose():
    import numpy as np

    from sanvic.offline_contact_error import compare_contact_masks

    reference = np.zeros((8, 8), np.uint8)
    prediction = reference.copy()
    reference[3, 3:6] = 255
    prediction[3, 3] = 1
    error = compare_contact_masks(reference, prediction)
    assert error == ContactMaskError('compared', 0, 2)
    rows = [('g', bound_contact_error(error, ReferenceError(1, 0))),
            ('g', bound_contact_error(compare_contact_masks(reference, None), None))]
    total, groups = summarize_contact_bounds(rows)
    assert total == groups['g']
    assert total.references == 2 and total.missing == 1
    assert total.outside[0] == 1 and total.indeterminate[1] == 1 and total.within[2] == 1
