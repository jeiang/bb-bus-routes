"""Tests for cross-source matching and the merge policy. Run with: python3 -m unittest"""

import unittest

import crossref
import merge


class NormalizationTest(unittest.TestCase):
    def test_route_numbers_drop_the_reverse_suffix(self):
        self.assertEqual(crossref.normalize_number(" 1a-r "), "1A")
        self.assertEqual(crossref.normalize_number("SCH  129"), "SCH 129")

    def test_endpoints_ignore_terminal_suffixes(self):
        self.assertEqual(crossref.normalize_endpoint("Princess Alice Bus Terminal"), "princess alice")
        self.assertEqual(crossref.normalize_endpoint("Oistins Terminal"), "oistins")
        self.assertEqual(crossref.normalize_endpoint("Fairchild Street Terminal"), "fairchild street")


class AgreementTest(unittest.TestCase):
    def test_verdicts(self):
        self.assertEqual(merge.agreement(["06:00"], ["06:00"]), "identical")
        self.assertEqual(merge.agreement(["06:00"], ["06:00", "07:00"]), "transportboard_subset")
        self.assertEqual(merge.agreement(["06:00", "07:00"], ["07:00"]), "transit246_subset")
        self.assertEqual(merge.agreement(["06:00"], ["07:00"]), "differs")
        self.assertEqual(merge.agreement([], ["07:00"]), "only_transit246")
        self.assertEqual(merge.agreement(["06:00"], []), "only_transportboard")
        self.assertEqual(merge.agreement([], []), "no_times")


class PathCoversTest(unittest.TestCase):
    def test_terminals_are_matched_against_the_stop_path(self):
        route_246 = {"from": "Alpha", "to": "Gamma", "stops": [{"name": "Alpha"}, {"name": "Beta"}]}
        covered = merge.path_covers({"from": "Alpha", "to": "Gamma"}, route_246)
        self.assertEqual(covered, {"from": True, "to": False})


if __name__ == "__main__":
    unittest.main()
