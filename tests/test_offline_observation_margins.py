from random import Random
from unittest import TestCase

from sanvic.offline_material_support import material_support
from sanvic.offline_motion_envelope import MotionSample
from sanvic.offline_observation_margins import ObservationMargins, observation_margins

S = 10**9
BASE = dict(segment_um=(-6, 6), normal_speed_um_s=10, tangent_speed_um_s=4,
            max_gap_ns=S, radii_um=(1, 1))


def rows(*values):
    return tuple(MotionSample(i, i*S, None if x is None else (x, x))
                 for i, x in enumerate(values))


def enumerate_losses(x, y, limit, config):
    def widen(axis, index, amount):
        return tuple(MotionSample(i.index, i.timestamp_ns, (i.bounds_um[0]-amount,
                                                           i.bounds_um[1]+amount))
                     if index is None or j == index else i for j, i in enumerate(axis))

    def first(index):
        for d in range(1, limit+1):
            result = material_support(widen(x, index, d), widen(y, index, d), **config)
            if result.forced_direction is None:
                return d
        return None

    return first(None), tuple(first(i) for i in range(len(x)))


class ObservationMarginTests(TestCase):
    def test_strict_endpoints_and_simultaneous_loss(self):
        x, y = rows(-5, 5), rows(0, 0)
        out = observation_margins(x, y, limit_um=4, **BASE)
        self.assertEqual(out, ObservationMargins("bounded", 1, 3, (4, 4)))
        self.assertEqual(observation_margins(x, y, limit_um=2, **BASE),
                         ObservationMargins("bounded", 1, None, (None, None)))

    def test_static_tangent_only_one_blocker(self):
        cfg = BASE | dict(tangent_speed_um_s=0)
        y = (MotionSample(0, 0, (-5, 5)), MotionSample(1, S, (-2, 4)),
             MotionSample(2, 2*S, (-5, 5)))
        self.assertEqual(observation_margins(rows(9, 0, -9), y, limit_um=8, **cfg),
                         ObservationMargins("bounded", -1, 1, (8, 1, 8)))

    def test_baseline_states_and_limits(self):
        x, y = rows(-5, 5), rows(0, 0)
        for axis, status in ((rows(-5, None), "unobserved"), (rows(-7, 7), "inconsistent"),
                             (rows(-1, 1), "bounded")):
            self.assertEqual(observation_margins(axis, y, limit_um=4, **BASE),
                             ObservationMargins(status))
        for bad in (True, 1.0, -1, 10**12, 10**12+1):
            with self.subTest(limit=bad), self.assertRaises(ValueError):
                observation_margins(x, y, limit_um=bad, **BASE)
        with self.assertRaises(ValueError):
            observation_margins(x, rows(0, 0, 0), limit_um=0, **BASE)

    def test_irregular_clock_against_direct_widening(self):
        rng = Random(419)
        checked = 0
        for _ in range(110):
            n = rng.randrange(2, 8)
            times = [2**60]
            for _ in range(n-1):
                times.append(times[-1]+rng.randint(S//2, S))
            sign = rng.choice((-1, 1))

            def band(i, value):
                return MotionSample(i+91, times[i], (value-rng.randrange(2), value+rng.randrange(2)))

            x = tuple(band(i, sign*(4*i-2*(n-1))) for i in range(n))
            y = tuple(band(i, rng.randint(-1, 1)) for i in range(n))
            config = BASE | dict(tangent_speed_um_s=rng.randrange(10),
                                 radii_um=(rng.randrange(2), rng.randrange(3)))
            out = observation_margins(x, y, limit_um=5, **config)
            if out.direction is not None:
                checked += 1
                self.assertEqual((out.joint_loss_um, out.individual_loss_um),
                                 enumerate_losses(x, y, 5, config))
        self.assertGreater(checked, 50)

    def test_from_metric_bands_with_realistic_scale_and_one_ns_gap(self):
        from sanvic.offline_metric_bands import metric_bands

        pairs = [metric_bands((x, 5, x, 5), domain=(0, 0, 10, 10),
                              homography=(100, 0, -500, 0, 100, -500, 0, 0, 1),
                              errors=(0,)*9, camera_foot_um=(0, 0, 0, 0),
                              camera_height_um=(10**6, 10**6), reference_height_um=(0, 0))
                 for x in (2, 8)]
        normal, tangent = (tuple(MotionSample(i, 2**63-2+i, bounds)
                                 for i, bounds in enumerate(axis)) for axis in zip(*pairs))
        cfg = dict(segment_um=(-101, 101), radii_um=(50, 50), max_gap_ns=1,
                   normal_speed_um_s=600*S, tangent_speed_um_s=100*S)
        self.assertEqual(observation_margins(normal, tangent, limit_um=250, **cfg),
                         ObservationMargins("bounded", 1, 1, (2, 2)))
