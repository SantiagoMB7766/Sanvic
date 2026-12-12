"""Exact discrete distances versus independent pairwise enumeration."""

from itertools import product

import numpy as np
import pytest

from sanvic.offline_contact_error import (
    ContactMaskError, compare_contact_masks, summarize_contact_errors,
)


def oracle(source, target):
    a, b = np.argwhere(source), np.argwhere(target)
    return int(np.abs(a[:, None, :] - b[None, :, :]).max(axis=2).min(axis=1).max())


def test_every_nonempty_pair_on_two_by_three_grid():
    masks = [np.array(bits, dtype=np.uint8).reshape(2, 3)
             for bits in product(range(2), repeat=6) if any(bits)]
    for a, b in product(masks, repeat=2):
        got = compare_contact_masks(a, b)
        ab, ba = oracle(b, a), oracle(a, b)
        assert got == ContactMaskError('compared', ab, ba)
        assert got.hausdorff_px == max(ab, ba)


def test_random_noncontiguous_read_only_and_nonbinary_masks():
    rng = np.random.default_rng(52)
    for _ in range(300):
        a = rng.integers(0, 5, (13, 18), dtype=np.uint8)[:, ::2]
        b = rng.integers(0, 5, (13, 18), dtype=np.uint8)[::-1, ::2]
        a[a < 4] = 0
        b[b < 3] = 0
        a[0, 0], b[-1, -1] = 17, 255
        a.flags.writeable = b.flags.writeable = False
        before = a.copy(), b.copy()
        got = compare_contact_masks(a, b)
        assert got == ContactMaskError('compared', oracle(b, a), oracle(a, b))
        assert np.array_equal(a, before[0]) and np.array_equal(b, before[1])


def test_extreme_distance_and_single_pixel():
    a, b = np.zeros((1, 4096), np.uint8), np.zeros((1, 4096), np.uint8)
    a[0, 0], b[0, -1] = 1, 255
    assert compare_contact_masks(a, b).hausdorff_px == 4095
    assert compare_contact_masks(a[:, :1], a[:, :1]).hausdorff_px == 0


def test_directed_error_is_not_symmetric_and_omissions_are_not_zero():
    a = np.array([[1, 0, 0, 0, 1]], dtype=np.uint8)
    b = np.array([[1, 0, 0, 0, 0]], dtype=np.uint8)
    assert compare_contact_masks(a, b) == ContactMaskError('compared', 0, 4)
    for pred, status in [(None, 'missing_prediction'), (b*0, 'empty_prediction')]:
        e = compare_contact_masks(a, pred)
        assert e == ContactMaskError(status)
        assert e.hausdorff_px is None


@pytest.mark.parametrize('bad', [None, [], np.zeros((0, 2), np.uint8),
    np.zeros((1, 1), np.int32), np.zeros((1, 1, 1), np.uint8),
    np.zeros((1, 4097), np.uint8), np.zeros((1000, 1000), np.uint8)])
def test_invalid_reference(bad):
    with pytest.raises(ValueError):
        compare_contact_masks(bad, None)


def test_empty_reference_and_different_shape_are_invalid():
    a = np.ones((3, 4), np.uint8)
    with pytest.raises(ValueError):
        compare_contact_masks(a*0, None)
    with pytest.raises(ValueError):
        compare_contact_masks(a, np.ones((4, 3), np.uint8))


@pytest.mark.parametrize('status,a,b', [('other', None, None), ('compared', True, 0),
    ('compared', -1, 0), ('compared', 4096, 0), ('compared', None, 0),
    ('empty_prediction', 0, 0), ('missing_prediction', None, 1)])
def test_invalid_error_records(status, a, b):
    with pytest.raises(ValueError):
        ContactMaskError(status, a, b)


def test_group_summary_keeps_all_reference_opportunities():
    errors = [('g1', ContactMaskError('compared', 1, 2)),
              ('g1', ContactMaskError('missing_prediction')),
              ('g2', ContactMaskError('compared', 3, 0)),
              ('g2', ContactMaskError('empty_prediction')),
              ('g3', ContactMaskError('missing_prediction'))]
    total, groups = summarize_contact_errors(iter(errors), radius_px=2)
    assert (total.references, total.compared, total.missing, total.empty) == (5, 2, 2, 1)
    assert (total.within_radius, total.outside_radius, total.max_observed_px) == (1, 1, 3)
    assert groups['g1'].references == 2 and groups['g1'].max_observed_px == 2
    assert groups['g2'].outside_radius == 1 and groups['g2'].empty == 1
    assert groups['g3'].max_observed_px is None and groups['g3'].compared == 0


@pytest.mark.parametrize('radius', [True, -1, 33, 1.0])
def test_radius_is_explicit_and_bounded(radius):
    with pytest.raises(ValueError):
        summarize_contact_errors([('g', ContactMaskError('compared', 1, 2))], radius_px=radius)


def test_summary_rejects_empty_or_bad_records():
    for records in [[], [('', ContactMaskError('missing_prediction'))], [('g', None)]]:
        with pytest.raises(ValueError):
            summarize_contact_errors(records, radius_px=1)
