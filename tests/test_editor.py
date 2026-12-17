# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from b2s_dmd_placer.detect import Rect
from b2s_dmd_placer.editor import MIN_SIZE, clamp_rect, drag_rect

IW, IH = 1920, 1080
START = Rect(160, 572, 1600, 400)


class TestDragRect(unittest.TestCase):
    def test_move(self):
        self.assertEqual(drag_rect(START, "move", 10, -20, IW, IH), Rect(170, 552, 1600, 400))
        # Stops at the image borders, size unchanged
        self.assertEqual(drag_rect(START, "move", 5000, 5000, IW, IH), Rect(320, 680, 1600, 400))
        self.assertEqual(drag_rect(START, "move", -5000, -5000, IW, IH), Rect(0, 0, 1600, 400))

    def test_resize_edges(self):
        self.assertEqual(drag_rect(START, "e", 50, 99, IW, IH), Rect(160, 572, 1650, 400))
        self.assertEqual(drag_rect(START, "w", 50, 99, IW, IH), Rect(210, 572, 1550, 400))
        self.assertEqual(drag_rect(START, "n", 99, -72, IW, IH), Rect(160, 500, 1600, 472))
        self.assertEqual(drag_rect(START, "s", 99, 8, IW, IH), Rect(160, 572, 1600, 408))

    def test_resize_corners(self):
        self.assertEqual(drag_rect(START, "se", 10, 20, IW, IH), Rect(160, 572, 1610, 420))
        self.assertEqual(drag_rect(START, "nw", -10, -20, IW, IH), Rect(150, 552, 1610, 420))

    def test_resize_limits(self):
        # Never beyond the image, never smaller than the minimum, never inverted
        self.assertEqual(drag_rect(START, "e", 5000, 0, IW, IH), Rect(160, 572, 1760, 400))
        self.assertEqual(drag_rect(START, "w", 5000, 0, IW, IH).w, MIN_SIZE)
        self.assertEqual(drag_rect(START, "n", 0, 5000, IW, IH).h, MIN_SIZE)
        self.assertEqual(drag_rect(START, "nw", -5000, -5000, IW, IH), Rect(0, 0, 1760, 972))

    def test_keep_ratio(self):
        r = drag_rect(START, "se", 100, 0, IW, IH, ratio=4.0)
        self.assertEqual(r, Rect(160, 572, 1700, 425))
        r = drag_rect(START, "w", -100, 0, IW, IH, ratio=4.0)
        self.assertEqual((r.x + r.w, r.y, r.w, r.h), (1760, 572, 1700, 425))  # anchored right / top
        r = drag_rect(START, "n", 0, -100, IW, IH, ratio=4.0)
        self.assertEqual((r.y + r.h, r.w / r.h), (972, 4.0))  # anchored bottom, centered
        # Limited by the image while keeping the ratio
        r = drag_rect(START, "se", 5000, 5000, IW, IH, ratio=4.0)
        self.assertLessEqual(r.x + r.w, IW)
        self.assertLessEqual(r.y + r.h, IH)
        self.assertAlmostEqual(r.w / r.h, 4.0, delta=0.02)

    def test_clamp(self):
        self.assertEqual(clamp_rect(Rect(-5, -5, 10000, 10000), IW, IH), Rect(0, 0, IW, IH))
        self.assertEqual(clamp_rect(Rect(1915, 1078, 1, 1), IW, IH), Rect(IW - MIN_SIZE, IH - MIN_SIZE, MIN_SIZE, MIN_SIZE))


if __name__ == "__main__":
    unittest.main()
