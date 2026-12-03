"""Tests for the transfer graph and the journey search. Run with: python3 -m unittest"""

import unittest

import graph
import journey


def stop(stop_id, name):
    return {"stop_id": stop_id, "name": name, "parish": "Test", "lat": 0.0, "lon": 0.0}


def route(route_id, number, stops):
    return {
        "id": route_id,
        "route_number": number,
        "from": stops[0]["name"] if stops else "",
        "to": stops[-1]["name"] if stops else "",
        "stops": stops,
    }


ALPHA_TO_GAMMA = route("a", "1", [stop(1, "Alpha"), stop(2, "Beta"), stop(3, "Gamma")])
GAMMA_TO_DELTA = route("b", "2", [stop(3, "Gamma"), stop(4, "Delta")])
DELTA_TO_EPSILON = route("c", "3", [stop(4, "Delta"), stop(5, "Epsilon")])
ISLAND = route("d", "4", [stop(6, "Island A"), stop(7, "Island B")])
SAME_NUMBER = route("e", "1", [stop(2, "Beta"), stop(8, "Zeta")])
ROUTES = [ALPHA_TO_GAMMA, GAMMA_TO_DELTA, DELTA_TO_EPSILON, ISLAND, SAME_NUMBER]
NETWORK = graph.build(ROUTES)
LATE_BOARDING = [
    route("g", "8", [stop(10, "S"), stop(11, "P"), stop(12, "Q")]),
    route("h", "9", [stop(12, "Q"), stop(13, "Z"), stop(11, "P")]),
]


class GraphTest(unittest.TestCase):
    def test_indexes_every_stop(self):
        self.assertEqual(NETWORK["stop_count"], 8)
        self.assertEqual(NETWORK["interchange_count"], 3)

    def test_components_split_disconnected_stops(self):
        sizes = sorted(component["stop_count"] for component in NETWORK["components"])
        self.assertEqual(sizes, [2, 6])

    def test_routes_without_stops_are_listed(self):
        empty = route("f", "9", [])
        built = graph.build(ROUTES + [empty])
        self.assertEqual(built["routes_without_stops"], ["f"])


class JourneyTest(unittest.TestCase):
    def numbers(self, start, goal, max_transfers=3):
        return [[leg["route_number"] for leg in journey_result["legs"]] for journey_result in journey.search(NETWORK, start, goal, max_transfers)]

    def test_direct(self):
        self.assertEqual(self.numbers(1, 3), [["1"]])

    def test_one_change(self):
        self.assertEqual(self.numbers(1, 4), [["1", "2"]])

    def test_two_changes(self):
        self.assertEqual(self.numbers(1, 5), [["1", "2", "3"]])

    def test_transfer_limit_is_respected(self):
        self.assertEqual(self.numbers(1, 5, max_transfers=1), [])

    def test_unreachable_stop(self):
        self.assertEqual(self.numbers(1, 6), [])

    def test_same_route_number_is_not_a_change(self):
        self.assertEqual(self.numbers(1, 8), [])

    def test_boarding_earlier_on_a_route_dominates(self):
        # Route 9 is reachable at P (its last stop) before Q (its first), so boarding at P
        # can never reach Z. The search must still consider boarding at Q.
        network = graph.build(LATE_BOARDING)
        journeys = journey.search(network, 10, 13)
        self.assertEqual([[leg["route_number"] for leg in found["legs"]] for found in journeys], [["8", "9"]])

    def test_stop_names_ignore_punctuation(self):
        self.assertEqual(journey.normalize("St. Lucy Church"), "st lucy church")

    def test_exact_stop_name_wins_then_substring(self):
        self.assertEqual([entry["name"] for entry in journey.match_stops(NETWORK, "gamma")], ["Gamma"])
        self.assertEqual([entry["name"] for entry in journey.match_stops(NETWORK, "amm")], ["Gamma"])

    def test_journey_reports_stops_travelled(self):
        found = journey.search(NETWORK, 1, 4)[0]
        self.assertEqual(found["changes"], 1)
        self.assertEqual(found["stops"], 3)


if __name__ == "__main__":
    unittest.main()
