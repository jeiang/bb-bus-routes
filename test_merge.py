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



def record(route_id, number, origin, destination, stop_names):
    return {
        "id": route_id,
        "route_number": number,
        "from": origin,
        "to": destination,
        "stops": [{"name": name} for name in stop_names],
        "sources": {},
    }


class ReturnKindTest(unittest.TestCase):
    def annotate(self, records):
        merge.annotate_returns(records, [])
        return {entry["id"]: entry for entry in records}

    def test_same_road_reverse(self):
        found = self.annotate([
            record("a", "1", "Alpha", "Gamma", ["Alpha", "Beta", "Gamma"]),
            record("b", "1", "Gamma", "Alpha", ["Gamma", "Beta", "Alpha"]),
        ])
        self.assertEqual(found["a"]["return_kind"], "reverse")
        self.assertEqual(found["a"]["return_partner"], "b")
        self.assertEqual(found["a"]["return_overlap"], 1.0)

    def test_reverse_on_a_different_road(self):
        found = self.annotate([
            record("c", "2", "Alpha", "Gamma", ["Alpha", "Beta", "Gamma"]),
            record("d", "2", "Gamma", "Alpha", ["Gamma", "Delta", "Alpha"]),
        ])
        self.assertEqual(found["c"]["return_kind"], "different_road")

    def test_through_service_continues_from_the_destination(self):
        found = self.annotate([
            record("e", "3", "Alpha", "Beta", ["Alpha", "Beta"]),
            record("f", "3", "Beta", "Zeta", ["Beta", "Zeta"]),
        ])
        self.assertEqual(found["e"]["return_kind"], "through")
        self.assertEqual(found["e"]["return_partner"], "f")
        self.assertEqual(found["e"]["through_partner"], "f")

    def test_reverse_is_not_mistaken_for_a_continuation(self):
        found = self.annotate([
            record("a", "1", "Alpha", "Gamma", ["Alpha", "Beta", "Gamma"]),
            record("b", "1", "Gamma", "Alpha", ["Gamma", "Beta", "Alpha"]),
        ])
        self.assertIsNone(found["a"]["through_partner"])

    def test_declared_loop_is_recorded_as_evidence(self):
        found = self.annotate([record("g", "4", "Alpha", "Alpha", ["Alpha", "Beta", "Delta"])])
        self.assertEqual(found["g"]["return_kind"], "none")
        self.assertEqual(found["g"]["return_evidence"], {"kind": "declared_loop"})

    def test_renamed_terminals_are_matched_by_stop_order(self):
        found = self.annotate([
            record("h", "5", "Alpha", "Gamma", ["Alpha", "Beta", "Gamma"]),
            record("i", "5", "Gamma Side", "Alpha Side", ["Gamma Side", "Gamma", "Beta", "Alpha", "Alpha Side"]),
        ])
        self.assertEqual(found["h"]["return_kind"], "reverse")
        self.assertEqual(found["h"]["return_partner"], "i")

    def test_one_way_without_evidence(self):
        found = self.annotate([record("j", "6", "Alpha", "Gamma", ["Alpha", "Beta", "Gamma"])])
        self.assertEqual(found["j"]["return_kind"], "none")
        self.assertIsNone(found["j"]["return_evidence"])


if __name__ == "__main__":
    unittest.main()
