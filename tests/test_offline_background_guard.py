from unittest import TestCase

import numpy as np

from sanvic.offline_background_guard import BackgroundGuard

ORIGINS = ((12, 12), (164, 12), (12, 164), (164, 164))


def image():
    return np.random.default_rng(39).integers(20, 230, (192, 192), np.uint8)


class BackgroundTests(TestCase):
    def test_exact_translation_grid_and_no_reference_adaptation(self):
        a = image()
        guard = BackgroundGuard(a, ORIGINS, max_shift_px=2)
        original = a.copy()
        a[:] = 0
        for dx in range(-6, 7):
            for dy in range(-6, 7):
                result = guard.check(np.roll(original, (dy, dx), (0, 1)))
                self.assertEqual(result.offsets, ((dx, dy),)*4)
                self.assertEqual(result.admitted, dx*dx + dy*dy <= 4)
        self.assertTrue(guard.check(original+12).admitted)
        guard.close()
        with self.assertRaises(RuntimeError):
            guard.check(original)

    def test_scale_extrapolated_at_image_edges(self):
        a = image()
        b = a.copy()
        for x, y in ORIGINS:
            dx, dy = (2 if x > 100 else -2), (2 if y > 100 else -2)
            b[y+dy:y+dy+16, x+dx:x+dx+16] = a[y:y+16, x:x+16]
        result = BackgroundGuard(a, ORIGINS, max_shift_px=3).check(b)
        self.assertEqual(result.reason, "background_shift")
        self.assertAlmostEqual(result.corner_shift_px, 95.5 * (2 / 76) * 2**.5)

    def test_local_disagreement_and_missing_texture(self):
        a = image()
        b = a.copy()
        b[12:28, 15:31] = a[12:28, 12:28]
        guard = BackgroundGuard(a, ORIGINS, max_shift_px=3)
        self.assertEqual(guard.check(b).reason, "inconsistent_background")
        b[:40, :40] = 100
        self.assertEqual(guard.check(b).reason, "weak_background")
        with self.assertRaises(ValueError):
            guard.check(a[:, :-1])

    def test_invalid_or_repetitive_reference(self):
        a = image()
        for limit in (True, -1, 4, float("nan")):
            with self.assertRaises(ValueError):
                BackgroundGuard(a, ORIGINS, max_shift_px=limit)
        for b in (np.zeros_like(a), np.tile(a[:, :2], (1, 96)), a.astype(float)):
            with self.assertRaises(ValueError):
                BackgroundGuard(b, ORIGINS, max_shift_px=1)
        with self.assertRaises(ValueError):
            BackgroundGuard(a, ORIGINS[::-1], max_shift_px=1)

    def test_fractional_motion_beyond_limit_in_all_directions(self):
        a = image()
        guard = BackgroundGuard(a, ORIGINS, max_shift_px=1)
        for axis in (0, 1):
            for direction in (-1, 1):
                step = np.roll(a, direction, axis)
                extra = np.roll(a, 2*direction, axis)
                inner = np.rint(.25*a + .75*step).astype(np.uint8)
                outer = np.rint(.75*step + .25*extra).astype(np.uint8)
                self.assertTrue(guard.check(inner).admitted)
                result = guard.check(outer)
                self.assertEqual(result.reason, "background_shift")
                self.assertGreater(result.corner_shift_px, 1)

    def test_fractional_noise_and_integer_disagreement(self):
        a = image()
        guard = BackgroundGuard(a, ORIGINS, max_shift_px=1)
        rng = np.random.default_rng(59)
        jitter = rng.integers(-4, 5, a.shape)
        self.assertTrue(guard.check((a+jitter).astype(np.uint8)).admitted)
        shifted = np.roll(a, 2, 1)
        self.assertFalse(guard.check((shifted+jitter).astype(np.uint8)).admitted)
