"""Regression tests for the vectorised image-processing functions."""

import os
import unittest

import numpy as np
from PIL import Image

import pycapt
from pycapt.make_captcha.noise import more_noise
from pycapt.solve_it.de_line import _fill_vertical_gaps, is_three0, rectify_mode

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestSolvePerf(unittest.TestCase):
    def setUp(self):
        self.img = Image.open(os.path.join(ROOT, "1.png"))

    def test_fill_vertical_gaps_exact_runs_only(self):
        col = [1, 0, 0, 1, 0, 0, 0, 1, 0, 0]
        # only the bounded run of exactly 2 zeros is filled; edges untouched
        self.assertEqual(is_three0(col, 2), [1, 1, 1, 1, 0, 0, 0, 1, 0, 0])
        self.assertEqual(is_three0(col, 3), [1, 0, 0, 1, 1, 1, 1, 1, 0, 0])
        m = np.array(col).reshape(-1, 1)
        self.assertTrue(np.array_equal(_fill_vertical_gaps(m, 0), m))

    def test_rectify_mode_no_recursion(self):
        mode = np.array([[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12]])
        out = pycapt.rectify_mode(mode, [1, 0, -1])
        # positive shifts left, negative shifts right (same as the old list slicing)
        self.assertEqual(out.tolist(), [[2, 3, 4, 1], [5, 6, 7, 8], [12, 9, 10, 11]])

    def test_dele_noise_iterations_change_result(self):
        a = np.asarray(pycapt.dele_noise(self.img, N=5, Z=1))
        b = np.asarray(pycapt.dele_noise(self.img, N=5, Z=3))
        self.assertEqual(a.shape, b.shape)
        self.assertFalse(np.array_equal(a, b))

    def test_cut_respects_max_width(self):
        img = pycapt.clear_train_img(pycapt.dele_noise(self.img, 4, 1))
        for w in (24, 30):
            pieces = list(pycapt.cut_img_to_mode_list(img, w))
            self.assertTrue(pieces)
            self.assertTrue(all(p.shape[1] == w for p in pieces))

    def test_more_noise_only_touches_edges(self):
        mode = np.ones((20, 20), dtype=int)
        mode[5:15, 5:15] = 0
        out = more_noise(mode.copy(), 1.0, 1, rng=np.random.default_rng(0))
        # interior of the black square and far background stay unchanged
        self.assertTrue((out[7:13, 7:13] == 0).all())
        self.assertTrue((out[0:3, :] == 1).all())
        self.assertEqual(out[4, 8], 0)


if __name__ == "__main__":
    unittest.main()
