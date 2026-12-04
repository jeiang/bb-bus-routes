"""Sort the parts whose order comes from the crawl, not from the data.

A rescrape re-reads the listing pages, so the order things come back in can move
without anything having changed. Sorting those lists keeps a monthly diff to the
rows that actually moved. Stop paths and stop sequences keep their order: that
order is the data.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

import common

DATA = os.path.join(ROOT, "data")


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as handle:
        return json.load(handle)


def main():
    board = load("transportboard.json")
    board["routes"].sort(key=lambda route: route["bus_id"])
    for route in board["routes"]:
        for field in ("special_notes", "places_of_interest"):
            if isinstance(route.get(field), list):
                route[field] = sorted(route[field])
    common.write_json(os.path.join(DATA, "transportboard.json"), board)

    transit = load("transit246.json")
    transit["routes"].sort(key=lambda route: route["slug"])
    common.write_json(os.path.join(DATA, "transit246.json"), transit)

    stops = load("transit246-stops.json")
    stops["stops"].sort(key=lambda stop: stop["slug"])
    for stop in stops["stops"]:
        stop["routes"].sort(key=lambda row: (row.get("route_number") or "", row.get("slug") or ""))
    common.write_json(os.path.join(DATA, "transit246-stops.json"), stops)

    print("canonical: sorted %d board routes, %d transit routes, %d stops"
          % (len(board["routes"]), len(transit["routes"]), len(stops["stops"])))


if __name__ == "__main__":
    main()
