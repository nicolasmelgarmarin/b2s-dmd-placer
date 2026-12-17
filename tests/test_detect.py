# SPDX-License-Identifier: GPL-3.0-or-later
import os
import random
import re
import unittest

import numpy as np

from b2s_dmd_placer.b2s_file import extract_dmd_image, image_luminance
from b2s_dmd_placer.detect import Rect, luminance, search_dmd_sub_frame, search_dmd_sub_frame_reference


def synthetic(width: int, height: int, seed: int) -> np.ndarray:
    """Luminance of a bright noisy image with a few dark, noisy rectangles."""
    rng = np.random.default_rng(seed)
    lum = rng.uniform(120, 255, size=(height, width)).astype(np.float32)
    for _ in range(rng.integers(1, 5)):
        w = int(rng.integers(width // 5, width))
        h = int(rng.integers(height // 6, height))
        x = int(rng.integers(0, width - w + 1))
        y = int(rng.integers(0, height - h + 1))
        lum[y:y + h, x:x + w] = rng.uniform(0, rng.uniform(5, 140), size=(h, w))
    # Some bright specks inside the dark areas, like the lit dots of a DMD frame
    specks = rng.random((height, width)) < 0.002
    lum[specks] = 250
    return lum


class TestDetectMatchesReference(unittest.TestCase):
    """The vectorized search must select exactly what the literal C++
    transcription selects."""

    def check(self, lum: np.ndarray, aspect: float = 4.0) -> Rect:
        fast = search_dmd_sub_frame(lum, aspect)
        ref = search_dmd_sub_frame_reference(lum, aspect)
        self.assertEqual(fast, ref)
        return fast

    def test_random_small_images(self):
        # Width < 960: padding 0
        for seed in range(12):
            with self.subTest(seed=seed):
                rng = random.Random(seed)
                self.check(synthetic(rng.randint(60, 240), rng.randint(20, 90), seed), aspect=rng.choice([4.0, 3.0, 8.0]))

    def test_random_images_with_padding(self):
        # Width >= 960: padding 1 (2 px from 1920 on, as on real backglasses)
        for seed in range(3):
            with self.subTest(seed=seed):
                self.check(synthetic(964, 70, 100 + seed))

    def test_uniform_images(self):
        self.assertTrue(self.check(np.full((40, 120), 255, np.float32)).empty)  # nothing dark
        self.assertFalse(self.check(np.zeros((40, 120), np.float32)).empty)    # all dark

    def test_tied_scores_pick_first_in_cpp_order(self):
        # Two identical dark boxes at mirrored positions score the same:
        # the first one in the C++ scan order must win
        lum = np.full((60, 200), 255, np.float32)
        lum[5:25, 20:100] = 0
        lum[35:55, 100:180] = 0
        self.check(lum)

    def test_dark_box(self):
        lum = np.full((100, 300), 255, np.float32)
        lum[20:70, 40:260] = 0  # 220x50 box, aspect 4.4 > 4: width fitted to 200
        self.assertEqual(self.check(lum), Rect(50, 20, 200, 50))


@unittest.skipUnless(os.environ.get("B2S_SAMPLE"), "set B2S_SAMPLE=<.directb2s> and B2S_EXPECTED=x,y,w,h")
class TestRealBackglass(unittest.TestCase):
    """Checks a real backglass against the area the VPX plugin saved for it."""

    def test_sample(self):
        with open(os.environ["B2S_SAMPLE"], "rb") as f:
            data = f.read()
        rect = search_dmd_sub_frame(image_luminance(extract_dmd_image(data)))
        expected = os.environ.get("B2S_EXPECTED")
        if expected:
            self.assertEqual(rect, Rect(*map(int, re.split(r"[,\s]+", expected.strip()))))
        else:
            self.assertFalse(rect.empty)


class TestLuminance(unittest.TestCase):
    def test_weights(self):
        rgb = np.array([[[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255]]], np.uint8)
        lum = luminance(rgb)
        np.testing.assert_allclose(lum[0], [0.299 * 255, 0.587 * 255, 0.114 * 255, 255], rtol=1e-5)
        self.assertEqual(lum.dtype, np.float32)

    def test_alpha_ignored(self):
        rgba = np.array([[[10, 20, 30, 0]]], np.uint8)
        self.assertAlmostEqual(float(luminance(rgba)[0, 0]), 0.299 * 10 + 0.587 * 20 + 0.114 * 30, places=4)


if __name__ == "__main__":
    unittest.main()
