"""Tests for the coarse-line snapping helper. Run with: python3 -m unittest"""

import unittest

import snap_paths


class PolylineTest(unittest.TestCase):
    def test_a_path_survives_encode_and_decode(self):
        points = [(13.01, -59.5), (13.013, -59.4995), (13.016, -59.5)]
        self.assertEqual(snap_paths.decode(snap_paths.encode(points)), points)

    def test_spacing_is_metres_per_point(self):
        # Two points about 1.1 km apart in a straight line along a meridian.
        self.assertAlmostEqual(snap_paths.spacing([(13.0, -59.5), (13.01, -59.5)]), 1112, delta=10)

    def test_a_single_point_has_no_spacing(self):
        self.assertEqual(snap_paths.spacing([(13.0, -59.5)]), 0.0)


if __name__ == "__main__":
    unittest.main()
