import math

import numpy as np
import unittest

from tbncut import roblook

# 5 samples a second, one rep every 2 s, for 40 s
MOTION = [0.5 + 0.5 * math.sin(2 * math.pi * (i / 5) / 2.0) for i in range(200)]


class RepLimit(unittest.TestCase):
    def test_a_long_set_is_cut_to_two_reps(self):
        a, b, n = roblook.two_reps(MOTION, 4.0, 30.0)
        self.assertLessEqual(n, roblook.MAX_REPS)
        self.assertLessEqual(len(roblook.rep_peaks(MOTION, a, b)), 2)
        self.assertLess(b - a, 6.0)

    def test_check_fails_when_a_set_shows_more_than_two_reps(self):
        shots = [{"clip": "x.mp4", "s": 4.0, "e": 14.0}]
        with self.assertRaises(ValueError):
            roblook.check_reps(shots, lambda clip: MOTION)

    def test_check_passes_two_reps_and_any_boxing(self):
        a, b, _ = roblook.two_reps(MOTION, 4.0, 30.0)
        roblook.check_reps([{"clip": "x.mp4", "s": a, "e": b}, {"clip": "y.mp4", "s": 0, "e": 30, "kind": "boxing"}], lambda clip: MOTION)


if __name__ == "__main__":
    unittest.main()


class Pushes(unittest.TestCase):
    def test_two_pushes_open_on_a_push_and_end_at_lockout(self):
        # 15 fps: up (negative) for 0.6 s every 2 s
        vy = np.array([(-1.0 if (i / 15) % 2 < 0.6 else 0.6) for i in range(150)])
        ups = roblook.pushes(vy, 10.0)
        a, b = roblook.two_pushes(ups)
        k = [u[0] for u in ups].index(a)  # opens on a push
        self.assertEqual(b, ups[k + 1][1])  # ends at the top of the next one
        self.assertEqual(sum(1 for u in ups if u[0] >= a and u[1] <= b), 2)

    def test_check_uses_counted_pushes(self):
        with self.assertRaises(ValueError):
            roblook.check_reps([{"clip": "x.mp4", "s": 0, "e": 9, "reps": 3}], lambda clip: MOTION)
