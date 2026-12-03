"""Tests for the transfer graph and the journey search. Run with: python3 -m unittest"""

import unittest

import graph
import journey


def stop(stop_id, name, lon=0.0, lat=0.0):
    return {"stop_id": stop_id, "name": name, "parish": "Test", "lat": lat, "lon": lon}


def route(route_id, number, stops, weekday=("08:00",), duration=10):
    return {
        "id": route_id,
        "route_number": number,
        "from": stops[0]["name"] if stops else "",
        "to": stops[-1]["name"] if stops else "",
        "stops": stops,
        "duration_minutes": duration,
        "timetable": {"transportboard": {"mon_fri": list(weekday), "saturday": [], "sunday": []}},
    }


# Roughly 1.1 km apart along one axis, so nothing is accidentally within walking distance.
ALPHA, BETA, GAMMA, DELTA, EPSILON = (
    stop(1, "Alpha", 0.00),
    stop(2, "Beta", 0.01),
    stop(3, "Gamma", 0.02),
    stop(4, "Delta", 0.03),
    stop(5, "Epsilon", 0.04),
)
NEAR_GAMMA = stop(6, "Near Gamma", 0.0218)  # about 200 m from Gamma
FAR = stop(7, "Far End", 0.05)
ZETA = stop(8, "Zeta", 1.0)
ISLAND_A, ISLAND_B = stop(9, "Island A", 2.0), stop(10, "Island B", 2.01)

ALPHA_TO_GAMMA = route("a", "1", [ALPHA, BETA, GAMMA], weekday=("08:00", "09:00"))
GAMMA_TO_EPSILON = route("b", "2", [GAMMA, DELTA, EPSILON], weekday=("08:30", "09:30"))
NEAR_GAMMA_TO_FAR = route("c", "3", [NEAR_GAMMA, FAR], weekday=("08:20",), duration=6)
SAME_NUMBER = route("e", "1", [BETA, ZETA], weekday=("08:05",))
ISLAND = route("d", "4", [ISLAND_A, ISLAND_B])
ROUTES = [ALPHA_TO_GAMMA, GAMMA_TO_EPSILON, NEAR_GAMMA_TO_FAR, SAME_NUMBER, ISLAND]
TIMETABLES = {route["id"]: route for route in ROUTES}
NETWORK = graph.build(ROUTES)

# A worse boarding position on the same route is reachable first, so the search has to
# prefer boarding later along the route at an earlier stop.
LATE_BOARDING = [
    route("g", "8", [stop(11, "S", 0.0), stop(12, "P", 0.01), stop(13, "Q", 0.02)]),
    route("h", "9", [stop(13, "Q", 0.02), stop(14, "Z", 0.03), stop(12, "P", 0.01)], weekday=("08:30",)),
]



ALPHA2, BETA2 = stop(20, "Alpha Two", 0.00), stop(21, "Beta Two", 0.01)
OLD_MARKET, MARKET_SQUARE = stop(22, "Old Market", 0.02), stop(23, "Market Square", 0.0218)
DELTA2, EPSILON2 = stop(24, "Delta Two", 0.05), stop(25, "Epsilon Two", 1.0)
REPAIR_ROUTES = [
    dict(route("r1", "1", [ALPHA2, BETA2, OLD_MARKET]), to="Market Square"),  # 200 m away, different name
    route("r2", "2", [ALPHA2, BETA2, DELTA2]),                                 # path already ends at its terminal
    dict(route("r3", "3", [ALPHA2, BETA2]), to="Epsilon Two"),                 # short of a terminal route 3 also serves
    route("r4", "3", [EPSILON2, ALPHA2]),                                      # the corroborating record
    route("r6", "6", [OLD_MARKET, MARKET_SQUARE]),                             # makes the neighbouring name a real stop
]
REPAIR_NETWORK = graph.build(REPAIR_ROUTES)


class TerminalRepairTest(unittest.TestCase):
    def terminals(self, route_id):
        return REPAIR_NETWORK["routes"][route_id]["terminals"]

    def test_terminal_reached_under_a_neighbouring_name(self):
        self.assertEqual(self.terminals("r1")["to"]["how"], "cluster")

    def test_path_that_already_ends_at_its_terminal(self):
        self.assertEqual(self.terminals("r2")["to"]["how"], "exact")

    def test_missing_terminal_is_appended_when_the_same_service_calls_there(self):
        verdict = self.terminals("r3")["to"]
        self.assertEqual(verdict["how"], "appended")
        self.assertEqual(REPAIR_NETWORK["routes"]["r3"]["stops"][-1], EPSILON2["stop_id"])

    def test_unavailable_terminal_is_reported_not_invented(self):
        orphan = dict(route("r5", "5", [ALPHA2, BETA2]), to="Zeta Two")
        built = graph.build(REPAIR_ROUTES + [orphan])
        verdict = built["routes"]["r5"]["terminals"]["to"]
        self.assertFalse(verdict["reached"])
        self.assertEqual(verdict["reason"], "no such stop")
        self.assertNotIn("Zeta Two", [stop["name"] for stop in built["stops"]])


class GraphTest(unittest.TestCase):
    def test_indexes_every_stop(self):
        self.assertEqual(NETWORK["stop_count"], 10)
        self.assertEqual(NETWORK["interchange_count"], 2)

    def test_components_split_disconnected_stops(self):
        self.assertEqual(sorted(component["stop_count"] for component in NETWORK["components"]), [2, 2, 6])

    def test_walking_distance_groups_stops_into_one_place(self):
        clusters = {entry["stop_id"]: entry["cluster_id"] for entry in NETWORK["stops"]}
        self.assertEqual(clusters[3], clusters[6])
        self.assertNotEqual(clusters[3], clusters[2])

    def test_walk_neighbours_respect_the_radius(self):
        by_id = {entry["stop_id"]: entry for entry in NETWORK["stops"]}
        self.assertEqual([neighbour[0] for neighbour in by_id[3]["walk"]], [6])
        self.assertEqual(by_id[2]["walk"], [])

    def test_offsets_scale_the_published_duration(self):
        profile = NETWORK["routes"]["a"]
        self.assertEqual(profile["offsets"][0], 0.0)
        self.assertEqual(profile["offsets"][-1], 10.0)
        self.assertAlmostEqual(profile["offsets"][1], 5.0, places=1)

    def test_routes_without_stops_are_listed(self):
        empty = route("f", "9", [])
        self.assertEqual(graph.build(ROUTES + [empty])["routes_without_stops"], ["f"])


class JourneyTest(unittest.TestCase):
    def plan(self, start, goal, departure="08:00", max_rides=3):
        return journey.search(NETWORK, TIMETABLES, start, goal, journey.to_minutes(departure), max_rides=max_rides)

    def test_direct_ride(self):
        found = self.plan(1, 3)
        self.assertEqual([leg["route_number"] for leg in found["legs"]], ["1"])
        self.assertEqual(found["arrive"], "08:10")

    def test_one_change_waits_for_the_connection(self):
        found = self.plan(1, 5)
        self.assertEqual([leg["route_number"] for leg in found["legs"]], ["1", "2"])
        self.assertEqual(found["legs"][1]["depart"], "08:30")
        self.assertEqual(found["arrive"], "08:40")
        self.assertEqual(found["rides"], 2)

    def test_later_departure_takes_the_next_bus(self):
        self.assertEqual(self.plan(1, 5, departure="08:20")["arrive"], "09:40")

    def test_walk_between_nearby_stops_is_a_leg(self):
        found = self.plan(1, 7)
        self.assertEqual([leg["type"] for leg in found["legs"]], ["ride", "walk", "ride"])
        self.assertEqual(found["legs"][1]["from"], "Gamma")
        self.assertEqual(found["legs"][1]["to"], "Near Gamma")
        self.assertLessEqual(found["legs"][1]["minutes"], 5)
        self.assertEqual(found["legs"][2]["route_number"], "3")

    def test_transfer_limit_is_respected(self):
        self.assertIsNone(self.plan(1, 5, max_rides=1))

    def test_unreachable_stop(self):
        self.assertIsNone(self.plan(1, 9))

    def test_same_route_number_is_not_a_change(self):
        self.assertIsNone(self.plan(1, 8))

    def test_boarding_earlier_on_a_route_dominates(self):
        network = graph.build(LATE_BOARDING)
        timetables = {route["id"]: route for route in LATE_BOARDING}
        found = journey.search(network, timetables, 11, 14, journey.to_minutes("08:00"))
        self.assertEqual([leg["route_number"] for leg in found["legs"]], ["8", "9"])



ONE_WAY = route("w", "7", [stop(30, "P30", 0.0), stop(31, "Q31", 0.01), stop(32, "R32", 0.02)], weekday=("08:00",), duration=10)
ONE_WAY_NETWORK = graph.build([ONE_WAY])
ONE_WAY_TIMETABLES = {"w": dict(ONE_WAY, return_kind="none", return_evidence={"kind": "declared_loop"})}


class InferredReturnTest(unittest.TestCase):
    def test_no_return_without_the_flag(self):
        self.assertIsNone(journey.search(ONE_WAY_NETWORK, ONE_WAY_TIMETABLES, 32, 30, journey.to_minutes("08:00")))

    def test_return_is_inferred_from_the_published_trip(self):
        found = journey.search(ONE_WAY_NETWORK, ONE_WAY_TIMETABLES, 32, 30, journey.to_minutes("08:00"), inferred=True)
        self.assertEqual([leg["route_number"] for leg in found["legs"]], ["7"])
        self.assertTrue(found["legs"][0]["inferred"])
        self.assertEqual(found["legs"][0]["depart"], "08:15")
        self.assertEqual(found["legs"][0]["minutes"], 10)
        self.assertEqual(found["arrive"], "08:25")

    def test_records_without_evidence_are_left_alone(self):
        plain = {"w": dict(ONE_WAY, return_kind="none", return_evidence=None)}
        self.assertIsNone(journey.search(ONE_WAY_NETWORK, plain, 32, 30, journey.to_minutes("08:00"), inferred=True))

    def test_reversed_path_mirrors_the_published_duration(self):
        routes, _ = journey.inferred_routes(ONE_WAY_NETWORK["routes"], ONE_WAY_TIMETABLES)
        synthetic = routes["w#return"]
        self.assertEqual(synthetic["stops"], [32, 31, 30])
        self.assertEqual(synthetic["offsets"], [0.0, 5.0, 10.0])

    def test_inferred_departures_wait_for_the_bus_to_arrive(self):
        _, timetables = journey.inferred_routes(ONE_WAY_NETWORK["routes"], ONE_WAY_TIMETABLES)
        times, _ = journey.departures(timetables["w#return"], "weekday", "auto")
        self.assertEqual([journey.to_clock(value) for value in times], ["08:15"])


class ClockTest(unittest.TestCase):
    def test_departure_lookup_wraps_past_midnight(self):
        self.assertEqual(journey.next_departure([10], 23 * 60 + 55), 10 + 24 * 60)
        self.assertIsNone(journey.next_departure([8 * 60], 9 * 60))

    def test_clock_formatting(self):
        self.assertEqual(journey.to_clock(8 * 60 + 5), "08:05")
        self.assertEqual(journey.to_clock(24 * 60 + 5), "00:05")

    def test_stop_names_ignore_punctuation(self):
        self.assertEqual(journey.normalize("St. Lucy Church"), "st lucy church")

    def test_stop_names_ignore_apostrophes(self):
        self.assertEqual(journey.normalize("Bubba's Sports Bar"), journey.normalize("Bubbas Sports Bar"))

    def test_exact_stop_name_wins_then_substring(self):
        self.assertEqual([entry["name"] for entry in journey.match_stops(NETWORK, "gamma")], ["Gamma"])
        self.assertEqual([entry["name"] for entry in journey.match_stops(NETWORK, "psilon")], ["Epsilon"])


if __name__ == "__main__":
    unittest.main()
