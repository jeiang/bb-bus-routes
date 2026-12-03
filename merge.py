"""Merge both sources into data/routes.json.

One record per route direction. Transit246 supplies the stop path; both sources
keep their schedules verbatim and each day carries a verdict saying how the two
compare, so no departure is invented or dropped. Routes that only one source has
are kept: a Transport Board route without a stop path can still be listed and
searched by terminal, and a Transit246 route without a counterpart still has
usable geometry.
"""

import argparse
import json
import os
import sys

import crossref
from common import timestamp, write_json

ROOT = os.path.dirname(os.path.abspath(__file__))
TB_INPUT = os.path.join(ROOT, "data", "transportboard.json")
T246_INPUT = os.path.join(ROOT, "data", "transit246.json")
STOPS_INPUT = os.path.join(ROOT, "data", "transit246-stops.json")
OUTPUT = os.path.join(ROOT, "data", "routes.json")


def load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def agreement(day_transportboard, day_transit246):
    if not day_transportboard and not day_transit246:
        return "no_times"
    if not day_transportboard:
        return "only_transit246"
    if not day_transit246:
        return "only_transportboard"
    left, right = set(day_transportboard), set(day_transit246)
    if left == right:
        return "identical"
    if left < right:
        return "transportboard_subset"
    if right < left:
        return "transit246_subset"
    return "differs"


def stop_index(stops):
    """(name, parish) -> {stop_id, slug} so merged stops carry Transit246's ids."""
    return {(stop["name"], stop["parish"]): {"stop_id": stop["stop_id"], "slug": stop["slug"]} for stop in stops}


def stop_path(route_246, index):
    path = []
    for stop in route_246["stops"]:
        entry = {"name": stop["name"], "parish": stop["parish"], "lat": stop["lat"], "lon": stop["lon"]}
        entry.update(index.get((stop["name"], stop["parish"]), {}))
        path.append(entry)
    return path


def path_evidence(tb_route, route_246):
    if not route_246 or not route_246["stops"]:
        return None
    described = tb_route or route_246
    return crossref.evidence({"from": described["from"], "to": described["to"]}, route_246)


def path_covers(tb_route, route_246):
    """Whether each named terminal appears anywhere in Transit246's stop path."""
    if not route_246 or not route_246["stops"]:
        return None
    described = tb_route or route_246
    names = {crossref.normalize_endpoint(stop["name"]) for stop in route_246["stops"]}
    return {
        "from": crossref.normalize_endpoint(described["from"]) in names,
        "to": crossref.normalize_endpoint(described["to"]) in names,
    }


def record(route_id, tb_route, route_246, index):
    source = route_246 or tb_route
    day_verdicts = {}
    timetable = {}
    if tb_route:
        timetable["transportboard"] = tb_route["timetable"]
    if route_246:
        timetable["transit246"] = route_246["timetable"]
    for tb_day, day_246 in crossref.DAYS:
        day_verdicts[tb_day] = agreement(
            tb_route["timetable"].get(tb_day, []) if tb_route else [],
            route_246["timetable"].get(day_246, []) if route_246 else [],
        )
    entry = {
        "id": route_id,
        "route_number": crossref.normalize_number(source["route_number"]),
        "from": tb_route["from"] if tb_route else route_246["from"],
        "to": tb_route["to"] if tb_route else route_246["to"],
        "stops": stop_path(route_246, index) if route_246 else [],
        # Does Transit246's stop path actually start and end at the named terminals?
        "path_evidence": path_evidence(tb_route, route_246),
        "path_covers": path_covers(tb_route, route_246),
        "duration_minutes": route_246.get("duration_minutes") if route_246 else None,
        "timetable": timetable,
        "agreement": day_verdicts,
        "sources": {},
    }
    if tb_route:
        entry["sources"]["transportboard"] = {"bus_id": tb_route["bus_id"], "name": tb_route.get("name")}
    if route_246:
        entry["sources"]["transit246"] = {
            "slug": route_246["slug"],
            "url": route_246["url"],
            "route_number_in_source": route_246["route_number"],
        }
    return entry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=OUTPUT)
    args = parser.parse_args()

    tb_routes = load(TB_INPUT)["routes"]
    routes_246 = load(T246_INPUT)["routes"]
    index = {}
    if os.path.exists(STOPS_INPUT):
        index = stop_index(load(STOPS_INPUT)["stops"])
        print("merge: indexed %d stops" % len(index), file=sys.stderr)

    matched, unmatched_tb, unmatched_246, _ = crossref.match(tb_routes, routes_246)
    tb_by_id = {route["bus_id"]: route for route in tb_routes}
    route_246_by_slug = {route["slug"]: route for route in routes_246}

    routes = []
    for pair in matched:
        routes.append(
            record(
                "transportboard:" + str(pair["transportboard"]["bus_id"]),
                tb_by_id[pair["transportboard"]["bus_id"]],
                route_246_by_slug[pair["transit246"]["slug"]],
                index,
            )
        )
    for tb_route in unmatched_tb:
        routes.append(record("transportboard:" + str(tb_route["bus_id"]), tb_route, None, index))
    for route_246 in unmatched_246:
        if route_246["route_number"].strip().upper().startswith("SCH"):
            continue
        routes.append(record("transit246:" + route_246["slug"], None, route_246, index))

    routes.sort(key=lambda route: (route["route_number"], route["from"]))
    write_json(
        args.output,
        {
            "generated_at": timestamp(),
            "sources": {"transportboard": TB_INPUT, "transit246": T246_INPUT, "crossref": "data/crossref.json"},
            "route_count": len(routes),
            "counts": {
                "both_sources": len(matched),
                "transportboard_only": len(unmatched_tb),
                "transit246_only": len(routes) - len(matched) - len(unmatched_tb),
            },
            "routes": routes,
        },
    )
    print("merge: wrote %s with %d routes" % (args.output, len(routes)), file=sys.stderr)


if __name__ == "__main__":
    main()
