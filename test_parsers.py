"""Parser tests against saved fixtures. Run with: python3 -m unittest"""

import os
import unittest

import scrape_transit246
import scrape_transportboard

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests", "fixtures")


def fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as handle:
        return handle.read()


class TransportBoardTest(unittest.TestCase):
    def setUp(self):
        self.route = scrape_transportboard.parse_detail(fixture("transportboard-bus-110.html"))

    def test_timetable_columns(self):
        timetable = self.route["timetable"]
        self.assertEqual(timetable["mon_fri"][0], "06:00")
        self.assertEqual(len(timetable["mon_fri"]), 17)
        self.assertEqual(len(timetable["saturday"]), 13)
        self.assertEqual(len(timetable["sunday"]), 12)

    def test_route_text(self):
        self.assertTrue(self.route["description"].startswith("Bus departs the Speightstown Terminal"))
        self.assertEqual(len(self.route["special_notes"]), 2)
        self.assertEqual(self.route["places_of_interest"][0], "Transport Board Speightstown Terminal")
        self.assertTrue(self.route["live_map_url"].startswith("https://nimbus.wialon.com/"))


class Transit246Test(unittest.TestCase):
    def setUp(self):
        self.route = scrape_transit246.parse_route(
            "fairchild-street-to-bowmanston", fixture("transit246-route-7a.html")
        )

    def test_identity(self):
        self.assertEqual(self.route["route_number"], "7A")
        self.assertEqual(self.route["title"], "Fairchild Street to Bowmanston")
        self.assertEqual(self.route["from"], "Fairchild Street Terminal")
        self.assertEqual(self.route["to"], "Massiah Street")

    def test_timetable_columns(self):
        timetable = self.route["timetable"]
        self.assertEqual(sorted(timetable), ["saturday", "sunday_holidays", "weekday"])
        self.assertEqual(timetable["weekday"][0], "06:15")
        self.assertEqual(timetable["weekday"][-1], "00:05")

    def test_road_path(self):
        path = self.route["path"]
        if not isinstance(path, str):
            self.fail("the route page should carry its road path")
        self.assertGreater(len(path), 1000)
        self.assertNotIn(" ", path)

    def test_stops_and_links(self):
        self.assertEqual(len(self.route["stops"]), 29)
        self.assertEqual(self.route["stops"][0]["parish"], "St. Michael")
        self.assertAlmostEqual(self.route["stops"][0]["lat"], 13.0961, places=3)
        self.assertEqual(self.route["parishes"], ["St. Michael", "St. George", "St. John"])
        self.assertEqual(self.route["return_route_slug"], "bowmanston-to-fairchild-street")
        self.assertTrue(self.route["timetable_pdf_url"].endswith("/timetable.pdf"))


if __name__ == "__main__":
    unittest.main()
