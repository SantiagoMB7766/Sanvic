import cv2
import numpy as np
import pytest

from sanvic.offline_bottle_tracking import BottleTracker, TrackingProfile, _rank_maps
from sanvic.temporal import ObservationRef


BOX = (55, 55, 105, 95)


def scene():
    a = np.full((180, 240), 80, np.uint8)
    a[55:95, 55:105] = np.random.default_rng(42).integers(0, 256, (40, 50), np.uint8)
    return a


def ref(i, t=None):
    return ObservationRef('bottle', i*40_000_000 if t is None else t, i)


def test_translation_rotation_and_scale_against_known_transform():
    a = scene()
    tracker = BottleTracker('bottle', BOX)
    initial = tracker.update(ref(0), a)
    assert initial.center == (79.5, 74.5)
    for i in range(1, 21):
        matrix = cv2.getRotationMatrix2D((79.5, 74.5), i*.5, 1+i*.003)
        matrix[:, 2] += [i, i*.3]
        b = cv2.warpAffine(a, matrix, (240, 180), borderValue=80)
        out = tracker.update(ref(i), b)
        assert out.reason == 'flow'
        assert out.segment == 1
        assert out.center == pytest.approx((79.5+i, 74.5+i*.3), abs=.8)
        physical = out.physical_observation()
        assert physical.ref == ref(i)
        assert physical.footprint is None
        assert not any((physical.continuous, physical.support_verified, physical.footprint_verified))


def test_occlusion_and_recovery_break_visual_segment():
    a = scene()
    tracker = BottleTracker('bottle', BOX)
    tracker.update(ref(0), a)
    out = tracker.update(ref(1), np.full(a.shape, 80, np.uint8))
    assert out.center is None
    b = cv2.warpAffine(a, np.float32([[1, 0, 50], [0, 1, 5]]), (240, 180), borderValue=80)
    recovered = tracker.update(ref(2), b)
    assert recovered.reason == 'reacquired'
    assert recovered.segment == 2
    assert recovered.center == pytest.approx((129.5, 79.5), abs=.01)
    assert recovered.break_reason is not None


def test_identical_distractor_is_ambiguous_even_with_flow():
    a = scene()
    tracker = BottleTracker('bottle', BOX)
    tracker.update(ref(0), a)
    b = a.copy()
    b[110:150, 160:210] = a[55:95, 55:105]
    out = tracker.update(ref(1), b)
    assert out.center is None and out.reason == 'ambiguous'


@pytest.mark.parametrize('kind', ['missing', 'index', 'clock'])
def test_loss_or_gap_never_bridges_segment(kind):
    a = scene()
    tracker = BottleTracker('bottle', BOX)
    tracker.update(ref(0), a)
    if kind == 'missing':
        assert tracker.update(ref(1), None).center is None
        out = tracker.update(ref(2), a)
    elif kind == 'index':
        out = tracker.update(ref(2), a)
    else:
        out = tracker.update(ref(1, 120_000_000), a)
    assert out.reason == 'reacquired' and out.segment == 2
    assert out.physical_observation().continuous is False


def test_block_boundary_does_not_reset_anchor_or_index():
    a = scene()
    tracker = BottleTracker('bottle', BOX)
    for i in range(258):
        out = tracker.update(ref(i), a)
        assert out.ref.frame_index == i
        assert out.segment == 1
        assert out.center == pytest.approx((79.5, 74.5), abs=.02)
    tracker.close()
    assert tracker._previous is None and not tracker._templates
    with pytest.raises(RuntimeError):
        tracker.update(ref(258), a)


@pytest.mark.parametrize('r', [ref(0), ref(1, 0), ObservationRef('other', 40, 1)])
def test_invalid_order_terminates_tracker(r):
    tracker = BottleTracker('bottle', BOX)
    tracker.update(ref(0), scene())
    with pytest.raises(ValueError):
        tracker.update(r, scene())
    with pytest.raises(RuntimeError):
        tracker.update(ref(2), scene())


@pytest.mark.parametrize('kw', [{'min_ncc': float('nan')}, {'min_separation': 0},
                               {'max_cycle_px': True}, {'max_gap_ns': 0}])
def test_invalid_profile(kw):
    with pytest.raises(ValueError):
        TrackingProfile(**kw)


@pytest.mark.parametrize('frame', [np.zeros((180, 240), np.uint8),
                                  np.zeros((180, 240), float),
                                  np.zeros((180, 240, 3), np.uint8)])
def test_invalid_frame_or_seed(frame):
    with pytest.raises(ValueError):
        BottleTracker('bottle', BOX).update(ref(0), frame)


def test_previous_frame_is_owned_and_feature_count_bounded():
    a = scene()
    tracker = BottleTracker('bottle', BOX)
    tracker.update(ref(0), a)
    assert len(tracker._points) <= 16
    a[:] = 0
    assert tracker.update(ref(1), scene()).center is not None


def test_missing_initial_frame_cannot_reseed_at_an_unverified_later_position():
    tracker = BottleTracker('bottle', BOX)
    assert tracker.update(ref(0), None).center is None
    with pytest.raises(ValueError, match='Missing initial'):
        tracker.update(ref(1), scene())


def test_nan_frame_and_shape_change_fail_closed():
    tracker = BottleTracker('bottle', BOX)
    tracker.update(ref(0), scene())
    with pytest.raises(ValueError):
        tracker.update(ref(1), np.zeros((181, 240), np.uint8))
    assert tracker._previous is None


def test_timestamp_above_float_exact_integer_range_stays_exact():
    tracker = BottleTracker('bottle', BOX)
    tracker.update(ref(0), scene())
    timestamp = 2**53+1
    a = tracker.update(ref(1, timestamp), scene())
    b = tracker.update(ref(2, timestamp+1), scene())
    assert a.ref.timestamp_ns == timestamp and b.ref.timestamp_ns == timestamp+1
    assert a.segment == b.segment == 2


def test_backward_inconsistency_cannot_be_filled_with_a_prediction(monkeypatch):
    tracker = BottleTracker('bottle', BOX)
    tracker.update(ref(0), scene())
    points = tracker._points.copy()
    calls = iter([(points, np.ones((len(points), 1), np.uint8), None),
                  (points+10, np.ones((len(points), 1), np.uint8), None)])
    monkeypatch.setattr(cv2, 'calcOpticalFlowPyrLK', lambda *args, **kwargs: next(calls))
    result = tracker.update(ref(1), np.full(scene().shape, 80, np.uint8))
    assert result.center is None and result.reason == 'insufficient_flow'


@pytest.mark.parametrize('dx,dy', [(50, 0), (0, 40), (50, 40), (-50, 0), (0, -40)])
@pytest.mark.parametrize('parallel', [False, True])
def test_touching_copies_veto_recovery_until_unique(dx, dy, parallel):
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import nullcontext

    seed = scene()
    pair = seed.copy()
    pair[55+dy:95+dy, 55+dx:105+dx] = seed[55:95, 55:105]
    with ThreadPoolExecutor(2) if parallel else nullcontext() as pool:
        tracker = BottleTracker('bottle', BOX, recovery_pool=pool)
        tracker.update(ref(0), seed)
        tracker.update(ref(1), None)
        ambiguous = tracker.update(ref(2), pair)
        assert ambiguous.center is None and ambiguous.segment is None
        assert ambiguous.reason == 'no_recovery'
        unique = tracker.update(ref(3), seed)
        assert unique.reason == 'reacquired' and unique.segment == 2
        assert unique.center == (79.5, 74.5)
        assert not unique.physical_observation().continuous


@pytest.mark.parametrize('size,offset,expected', [
    (16, -16, .05),  # smaller template touches the left edge
    (16, 20, .05),   # smaller template touches the right edge
    (28, 18, .05),   # larger template overlaps but was already a competitor
    (16, 19, 1.),   # one shared column within the local window
])
def test_multiscale_competitor_window(monkeypatch, size, offset, expected):
    from sanvic.offline_bottle_tracking import _peak

    gray = np.zeros((80, 100), np.uint8)
    templates = (gray[:20, :20], gray[:size, :size])

    def response(image, template, method):
        side = template.shape[0]
        scores = np.zeros((81-side, 101-side), np.float32)
        if side == 20:
            scores[30, 40] = 1.
        else:
            scores[30, 40+offset] = .95
        return scores

    monkeypatch.setattr(cv2, 'matchTemplate', response)
    _, _, separation = _peak(gray, templates)
    assert separation == pytest.approx(expected)


@pytest.mark.parametrize('cause', ['ambiguous', 'weak_features'])
def test_rejected_seed_cannot_start_a_later_segment(cause, monkeypatch):
    tracker = BottleTracker('bottle', BOX)
    first = scene()
    with monkeypatch.context() as patch:
        if cause == 'ambiguous':
            first[55:95, 105:155] = first[55:95, 55:105]
        else:
            patch.setattr(tracker, '_features', lambda *_: None)
        assert tracker.update(ref(0), first).reason == cause
    assert tracker.update(ref(1), None).reason == 'missing_frame'
    for i in (2, 3):
        track = tracker.update(ref(i), scene(), support_box=(40, 40, 120, 110))
        assert track.ref == ref(i)
        assert track.center is track.corners is track.segment is None
        assert track.reason == 'no_recovery'
    assert not tracker._templates and tracker._previous is None
    with pytest.raises(ValueError, match='shape changed'):
        tracker.update(ref(4), scene()[:-1])


def _reference_rank(maps):
    from math import ceil, floor

    peaks = []
    for response, w, h, ox, oy in maps:
        _, maximum, _, (px, py) = cv2.minMaxLoc(response)
        peaks.append((maximum, px+ox, py+oy, w, h))
    score, x, y, w, h = max(peaks)
    competitor = -1.
    for response, tw, th, ox, oy in maps:
        # Independent pixel membership oracle: overlap AND local window.
        cols = np.arange(response.shape[1]) + ox
        rows = np.arange(response.shape[0]) + oy
        horizontal = ((cols >= floor(x+w/2-tw/2-w))
                      & (cols < ceil(x+w/2-tw/2+w+1))
                      & (cols < x+w) & (cols+tw > x))
        vertical = ((rows >= floor(y+h/2-th/2-h))
                    & (rows < ceil(y+h/2-th/2+h+1))
                    & (rows < y+h) & (rows+th > y))
        response[vertical[:, None] & horizontal[None, :]] = -2
        competitor = max(competitor, float(cv2.minMaxLoc(response)[1]))
    polygon = np.array(((x, y), (x+w-1, y), (x+w-1, y+h-1), (x, y+h-1)), dtype=float)
    return polygon, score, score-competitor


@pytest.mark.parametrize('ties', [False, True])
def test_rank_cached_maxima_match_pixel_oracle(ties):
    rng = np.random.default_rng(1322)
    for _ in range(200):
        maps = []
        for _ in range(int(rng.integers(1, 16))):
            h, w = rng.integers(1, 24, size=2)
            tw, th = map(int, rng.integers(1, 80, size=2))
            ox, oy = map(int, rng.integers(0, 100, size=2))
            scores = (rng.choice([-1., -.5, 0., .5, 1.], (h, w)) if ties
                      else rng.uniform(-1, 1, (h, w)))
            maps.append((scores.astype(np.float32), tw, th, ox, oy))
        reference = [(response.copy(), *geometry) for response, *geometry in maps]
        expected = _reference_rank(reference)
        observed = _rank_maps(maps)
        np.testing.assert_array_equal(observed[0], expected[0])
        assert observed[1:] == expected[1:]
        for actual, baseline in zip(maps, reference):
            np.testing.assert_array_equal(actual[0], baseline[0])


def test_rank_reuses_surviving_and_bounded_maxima(monkeypatch):
    winner = np.array([[1., .2]], np.float32)
    disjoint = np.array([[.9, .8]], np.float32)
    bounded = np.array([[.7, .6]], np.float32)
    maps = [(winner, 20, 20, 20, 20), (disjoint, 10, 10, 40, 20),
            (bounded, 10, 10, 20, 20)]
    original = cv2.minMaxLoc
    scanned = []

    def count(response):
        scanned.append(response)
        return original(response)

    monkeypatch.setattr(cv2, 'minMaxLoc', count)
    polygon, score, separation = _rank_maps(maps)
    assert len(scanned) == 4  # Three initial maxima, only the winner rescanned.
    assert scanned[-1] is winner
    np.testing.assert_array_equal(polygon, [[20, 20], [39, 20], [39, 39], [20, 39]])
    assert score == 1.
    assert separation == pytest.approx(.1)
    np.testing.assert_array_equal(winner, [[-2., -2.]])
    np.testing.assert_array_equal(bounded, [[-2., -2.]])
    np.testing.assert_array_equal(disjoint, np.array([[.9, .8]], np.float32))


def _full_frame_features(gray, polygon):
    # Independent reference: the previous complete-frame extraction.
    mask = np.zeros(gray.shape, np.uint8)
    cv2.fillConvexPoly(mask, np.rint(polygon).astype(np.int32), 255)
    mask = cv2.erode(mask, np.ones((3, 3), np.uint8))
    return cv2.goodFeaturesToTrack(gray, 16, .01, 4, mask=mask, blockSize=3)


@pytest.mark.parametrize('texture', ['random', 'repeated', 'flat'])
@pytest.mark.parametrize('strided', [False, True])
def test_archive_feature_band_matches_full_frame(texture, strided, monkeypatch):
    rng = np.random.default_rng(20261224)
    gray = rng.integers(0, 256, (159, 478 if strided else 239), np.uint8)
    if strided:
        gray = gray[:, ::2]
    if texture == 'repeated':
        gray[:] = (np.indices(gray.shape) // 5).sum(axis=0) % 2 * 255
    elif texture == 'flat':
        gray.fill(97)
    tracker = BottleTracker('bottle', BOX)
    original = cv2.goodFeaturesToTrack
    seen = []

    def recorded(image, *args, **kwargs):
        seen.append((image, kwargs['mask'].shape))
        return original(image, *args, **kwargs)

    monkeypatch.setattr(cv2, 'goodFeaturesToTrack', recorded)
    for x, y in [(2, 2), (192, 112), (38.5, 58.5), (72.5, 81.5), (0, 0), (12, -5)]:
        polygon = np.array([[x, y], [x+43, y+6], [x+37, y+43], [x, y+36]])
        expected = _full_frame_features(gray, polygon)
        actual = tracker._features(gray, polygon)
        band, mask_shape = seen[-1]
        assert band.shape == mask_shape and band.shape[1] == gray.shape[1]
        assert np.shares_memory(gray, band)
        assert band.shape[0] <= 51 if y >= 0 else band.shape == gray.shape
        if expected is None:
            assert actual is None
        else:
            assert actual is not None and actual.dtype == expected.dtype
            np.testing.assert_array_equal(actual, expected)
    tracker.close()


@pytest.mark.parametrize('height,width', [(160, 240), (480, 640), (640, 480)])
def test_archive_band_preserves_tracking_trace(height, width):
    class FullFrameTracker(BottleTracker):
        def _features(self, gray, polygon):
            return _full_frame_features(gray, polygon)

    seed = np.full((height, width), 80, np.uint8)
    seed[55:95, 55:105] = np.random.default_rng(42).integers(0, 256, (40, 50), np.uint8)
    duplicate = seed.copy()
    duplicate[height-45:height-5, width-55:width-5] = seed[55:95, 55:105]
    shifted = cv2.warpAffine(seed, np.float32([[1, 0, 2], [0, 1, 1]]),
                             (width, height), borderValue=80)
    reference, candidate = FullFrameTracker('bottle', BOX), BottleTracker('bottle', BOX)
    reasons = []
    try:
        for i, frame in enumerate((seed, shifted, seed, duplicate, None, seed, shifted)):
            expected = reference.update(ref(i), frame)
            actual = candidate.update(ref(i), frame)
            assert actual == expected
            assert not actual.physical_observation().continuous
            reasons.append(actual.reason)
            if reference._points is None:
                assert candidate._points is None
            else:
                np.testing.assert_array_equal(candidate._points, reference._points)
        assert reasons == ['seed', 'flow', 'flow', 'ambiguous', 'missing_frame', 'reacquired', 'flow']
    finally:
        reference.close()
        candidate.close()


def test_accepted_flow_rectifies_once_and_discards_vetoed_patch(monkeypatch):
    from sanvic import offline_bottle_tracking as tracking

    original = tracking._rectify
    calls = []

    def counted(image, polygon, shape):
        calls.append(shape)
        return original(image, polygon, shape)

    monkeypatch.setattr(tracking, '_rectify', counted)
    tracker = BottleTracker('bottle', BOX)
    seed = scene()
    try:
        tracker.update(ref(0), seed)
        for i in range(1, 21):
            matrix = cv2.getRotationMatrix2D((79.5, 74.5), i*.5, 1+i*.003)
            matrix[:, 2] += [i, i*.3]
            frame = cv2.warpAffine(seed, matrix, (240, 180), borderValue=80)
            result = tracker.update(ref(i), frame)
            assert result.reason == 'flow'
            assert len(calls) == i + 1
            expected = original(frame, np.asarray(result.corners), (40, 50))
            np.testing.assert_array_equal(tracker._patch, expected)
        rejected = tracker.update(ref(21), frame, support_box=(1., 1., 10., 10.))
        assert rejected.reason == 'detector_disagreement'
        assert tracker._patch is None
        recovered = tracker.update(ref(22), seed)
        assert recovered.reason == 'reacquired' and recovered.segment == 2
        np.testing.assert_array_equal(tracker._patch, original(seed, np.asarray(recovered.corners), (40, 50)))
    finally:
        tracker.close()


@pytest.mark.parametrize('scale', [.85, 1.15])
def test_seed_guard_vetoes_scaled_copy_without_redirecting_flow(scale):
    image = scene()
    pair = image.copy()
    copy = cv2.resize(image[55:95, 55:105], (round(50*scale), round(40*scale)))
    h, w = copy.shape
    pair[110:110+h, 150:150+w] = copy
    normal = BottleTracker('bottle', BOX)
    guarded = BottleTracker('bottle', BOX, seed_guard=True)
    try:
        for i, frame in enumerate((image, pair, pair, image, image, None, image)):
            expected = normal.update(ref(i), frame)
            actual = guarded.update(ref(i), frame)
            assert actual.ref == expected.ref
            if i in (1, 2):
                assert expected.reason == 'flow'
                assert actual.reason == 'ambiguous' and actual.break_reason == 'seed_veto'
                assert actual.center is actual.corners is actual.segment is None
            else:
                assert actual.center == expected.center and actual.corners == expected.corners
                assert actual.segment == (1, None, None, 2, 2, None, 3)[i]
            if i == 3:
                assert actual.reason == 'reacquired' and actual.break_reason == 'seed_veto'
            if i == 6:
                assert actual.reason == 'reacquired' and actual.break_reason == 'recovery_break'
    finally:
        normal.close()
        guarded.close()


def test_seed_guard_preserves_light_change_and_never_extends_baseline():
    image = scene()
    bright = cv2.convertScaleAbs(image, alpha=.75, beta=32)
    normal = BottleTracker('bottle', BOX)
    guarded = BottleTracker('bottle', BOX, seed_guard=True)
    try:
        for i, width in enumerate((0, 0, 5, 10, 15, 20, 25, 30, 40, 50, 0)):
            frame = (image if not i else bright).copy()
            frame[55:95, 55:55+width] = 92
            base = normal.update(ref(i), frame)
            out = guarded.update(ref(i), frame)
            if i in (0, 1, 10):
                assert out.center is not None
            if width == 50:
                assert out.center is None
            if out.center is not None:
                assert (out.ref, out.center, out.corners) == (base.ref, base.center, base.corners)
            if normal._patch is not None:
                np.testing.assert_array_equal(normal._patch, guarded._patch)
    finally:
        normal.close()
        guarded.close()


def test_seed_veto_checks_initial_appearance_even_with_unique_current_patch():
    from sanvic.offline_bottle_tracking import _corners, _seed_veto

    image = scene()
    patch = image[55:95, 55:105].copy()
    templates = (patch, patch, patch)
    inverse = 255 - patch
    image[55:95, 55:105] = inverse
    assert _seed_veto(image, inverse, _corners(55, 55, 50, 40),
                      templates, TrackingProfile()) == 'appearance_changed'


def test_seed_guard_disjoint_peak_against_pixel_sets():
    from sanvic.offline_bottle_tracking import _outside_peak

    rng = np.random.default_rng(30)
    for _ in range(120):
        width, height, w, h = map(int, rng.integers(1, 8, size=4))
        x, y = map(int, rng.integers(0, 6, size=2))
        response = rng.uniform(-1, 1, (13-height, 13-width)).astype(np.float32)
        occupied = {(x+i, y+j) for i in range(w) for j in range(h)}
        expected = max((float(value) for (b, a), value in np.ndenumerate(response)
                        if occupied.isdisjoint((a+i, b+j) for i in range(width)
                                               for j in range(height))), default=-1.)
        assert _outside_peak(response, width, height, (x, y, w, h)) == expected


@pytest.mark.parametrize('bad', [1, 0, None, 'true'])
def test_seed_guard_flag_is_explicit(bad):
    with pytest.raises(ValueError):
        BottleTracker('bottle', BOX, seed_guard=bad)


@pytest.mark.parametrize('side', ['left', 'right', 'top', 'bottom'])
@pytest.mark.parametrize('scale', [.85, 1., 1.15])
def test_partial_support_odd_geometry_and_disjoint_competitor(side, scale):
    from sanvic.offline_bottle_tracking import _corners, _partial_region

    seed = np.random.default_rng(42).integers(0, 256, (41, 51), np.uint8)
    templates = tuple(cv2.resize(seed, (round(51*s), round(41*s))) for s in (.85, 1., 1.15))
    x, y, w, h = {'left': (0, 0, 25, 41), 'right': (25, 0, 26, 41),
                  'top': (0, 0, 51, 20), 'bottom': (0, 20, 51, 21)}[side]
    patch = np.full_like(seed, 80)
    patch[y:y+h, x:x+w] = seed[y:y+h, x:x+w]
    image = np.full((150, 210), 80, np.uint8)
    image[30:71, 20:71] = patch
    polygon = _corners(20, 30, 51, 41)

    def evaluate():
        return _partial_region(ref(1), image, patch, polygon, templates, TrackingProfile())

    region = evaluate()
    assert region.side == side and region.ref == ref(1)
    np.testing.assert_allclose(region.corners, _corners(20+x, 30+y, w, h))
    copy = cv2.resize(seed, (round(51*scale), round(41*scale)))
    image[80:80+copy.shape[0], 120:120+copy.shape[1]] = copy
    assert evaluate() is None
    image[80:, :] = 80
    image[80:80+h, 120:120+w] = patch[y:y+h, x:x+w]
    assert evaluate() is None


@pytest.mark.parametrize('bits', [0, 1, 6, 9, 7, 15])
def test_partial_support_needs_exactly_one_coherent_half(bits):
    from sanvic.offline_bottle_tracking import _corners, _partial_region

    original = scene()
    seed = original[55:95, 55:105].copy()
    patch = original[55:95, 55:105]
    for i in range(4):
        if not bits & (1 << i):
            y, x = i//2*20, i%2*25
            patch[y:y+20, x:x+25] = 100
    assert _partial_region(ref(2), original, patch, _corners(55, 55, 50, 40),
                           (seed, seed, seed), TrackingProfile()) is None


def test_repeated_frame_guard_invalidates_one_pixel_and_gaps(monkeypatch):
    from sanvic import offline_bottle_tracking as tracking

    calls = []
    original = tracking._seed_veto

    def counted(*args):
        calls.append(True)
        return original(*args)

    monkeypatch.setattr(tracking, '_seed_veto', counted)
    tracker = BottleTracker('bottle', BOX, seed_guard=True)
    image = scene()
    try:
        # Keep the proposal fixed so this test isolates the reuse conditions.
        tracker.update(ref(0), image)
        def fixed(gray):
            return tracker._polygon, 'flow', 1., 10, 0., tracker._patch
        monkeypatch.setattr(tracker, '_flow', fixed)
        for i in range(1, 11):
            assert tracker.update(ref(i), image.copy()).ref == ref(i)
        assert len(calls) == 1
        image[0, 0] += 1
        tracker.update(ref(11), image)
        assert len(calls) == 2
        tracker.update(ref(12), None)
        assert tracker.update(ref(13), image).reason == 'reacquired'
        assert len(calls) == 3
    finally:
        tracker.close()


def test_partial_region_real_flow_never_replaces_primary_track():
    rng = np.random.default_rng(61)
    seed = rng.integers(0, 256, (96, 96), np.uint8)
    cover = rng.integers(0, 256, (48, 96), np.uint8)
    baseline = BottleTracker('bottle', (40, 40, 136, 136), seed_guard=True)
    extended = BottleTracker('bottle', (40, 40, 136, 136), seed_guard=True, partial_support=True)
    seen = []
    try:
        for i, weight in enumerate([0, .2, .4, .6, .8, 1., 1.]):
            image = np.full((180, 240), 80, np.uint8)
            image[40:136, 40:136] = seed
            image[88:136, 40:136] = cv2.addWeighted(seed[48:], 1-weight, cover, weight, 0)
            out = extended.update(ref(i), image)
            assert out == baseline.update(ref(i), image)
            if extended.partial is not None:
                assert out.center is None and out.segment is None
                assert extended.partial.side == 'top' and extended.partial.ref == out.ref
                seen.append(i)
        assert 6 in seen
        extended.update(ref(7), None)
        assert extended.partial is None
    finally:
        extended.close()
        baseline.close()
    assert extended.partial is None


@pytest.mark.parametrize('options', [dict(partial_support=True), dict(seed_guard=True, partial_support=1)])
def test_partial_support_requires_explicit_guard(options):
    with pytest.raises(ValueError):
        BottleTracker('bottle', BOX, **options)

def test_diagnostic_only_retains_unguarded_track_and_same_partial_region():
    rng = np.random.default_rng(61)
    seed = rng.integers(0, 256, (96, 96), np.uint8)
    cover = rng.integers(0, 256, (48, 96), np.uint8)
    normal = BottleTracker('bottle', (40, 40, 136, 136))
    guarded = BottleTracker('bottle', (40, 40, 136, 136), seed_guard=True, partial_support=True)
    diagnostic = BottleTracker('bottle', (40, 40, 136, 136), seed_guard=True,
                               partial_support=True, diagnostic_only=True)
    seen = []
    try:
        for i, weight in enumerate([0, .2, .4, .6, .8, 1., 1., None, 0.]):
            image = None
            if weight is not None:
                image = np.full((180, 240), 80, np.uint8)
                image[40:136, 40:136] = seed
                image[88:136, 40:136] = cv2.addWeighted(seed[48:], 1-weight, cover, weight, 0)
            primary = normal.update(ref(i), image)
            guarded.update(ref(i), image)
            assert diagnostic.update(ref(i), image) == primary
            assert diagnostic.partial == guarded.partial
            if diagnostic.partial is not None:
                seen.append(i)
        assert 6 in seen
    finally:
        for tracker in (normal, guarded, diagnostic):
            tracker.close()
    assert diagnostic.partial is None


@pytest.mark.parametrize('options', [dict(diagnostic_only=True),
    dict(seed_guard=True, diagnostic_only=True),
    dict(seed_guard=True, partial_support=True, diagnostic_only=1)])
def test_diagnostic_only_requires_explicit_partial_mode(options):
    with pytest.raises(ValueError):
        BottleTracker('bottle', BOX, **options)
