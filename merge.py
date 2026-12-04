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
        # The road the bus follows, as Transit246's encoded polyline.
        "path": route_246.get("path") if route_246 else None,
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


SAME_ROAD = 0.6


def stop_names(entry):
    return [stop["name"] for stop in entry["stops"]]


def overlap(first, second):
    left, right = set(stop_names(first)), set(stop_names(second))
    if not left or not right:
        return None
    return len(left & right) / len(left | right)


def endpoints_swapped(first, second):
    return crossref.normalize_endpoint(second["from"]) == crossref.normalize_endpoint(first["to"]) and crossref.normalize_endpoint(second["to"]) == crossref.normalize_endpoint(first["from"])


def order_reversed(first, second):
    """True when the stops the two records share appear in opposite order."""
    positions = {name: index for index, name in enumerate(stop_names(second))}
    pairs = [(index, positions[name]) for index, name in enumerate(stop_names(first)) if name in positions]
    if len(pairs) < 3:
        return False
    concordant = sum(1 for i in range(len(pairs)) for j in range(i + 1, len(pairs)) if pairs[i][1] < pairs[j][1])
    return len(pairs) * (len(pairs) - 1) // 2 - concordant > concordant


def annotate_returns(routes, routes_246):
    """Say how each record can be travelled back, and what evidence exists when it cannot."""
    by_slug = {route["slug"]: route for route in routes_246}
    by_246_slug = {route["sources"].get("transit246", {}).get("slug"): route for route in routes if route["sources"].get("transit246")}
    groups = {}
    for route in routes:
        groups.setdefault(crossref.normalize_number(route["route_number"]), []).append(route)

    for route in routes:
        candidates = [other for other in groups[crossref.normalize_number(route["route_number"])] if other is not route]
        linked = (by_slug.get(route["sources"].get("transit246", {}).get("slug")) or {}).get("return_route_slug")
        if linked and by_246_slug.get(linked) is not None and by_246_slug[linked] is not route:
            candidates.append(by_246_slug[linked])

        reversals = [(overlap(route, other), other) for other in candidates if endpoints_swapped(route, other) or order_reversed(route, other)]
        reversed_ids = {other["id"] for _, other in reversals}
        through = [
            other
            for other in candidates
            if other["id"] not in reversed_ids and crossref.normalize_endpoint(other["from"]) == crossref.normalize_endpoint(route["to"])
        ]
        route["through_partner"] = through[0]["id"] if through else None

        if reversals:
            score, partner = max(reversals, key=lambda pair: (pair[0] is not None, pair[0] or 0))
            route["return_kind"] = "reverse" if score is None or score >= SAME_ROAD else "different_road"
            route["return_partner"] = partner["id"]
            route["return_overlap"] = round(score, 2) if score is not None else None
        elif through:
            route["return_kind"] = "through"
            route["return_partner"] = through[0]["id"]
            route["return_overlap"] = None
        else:
            route["return_kind"] = "none"
            route["return_partner"] = None
            route["return_overlap"] = None
            route["return_evidence"] = reverse_evidence(route, routes)


def reverse_evidence(route, routes):
    """What suggests a one-way record still runs back, recorded rather than assumed."""
    if crossref.normalize_endpoint(route["from"]) == crossref.normalize_endpoint(route["to"]):
        return {"kind": "declared_loop"}
    best = None
    for other in routes:
        if other is route or other["route_number"] == route["route_number"]:
            continue
        if not order_reversed(route, other):
            continue
        score = overlap(route, other)
        if score is None or score < 0.5:
            continue
        if best is None or score > best[0]:
            best = (score, other)
    if best:
        return {"kind": "reverse_under_another_number", "route_id": best[1]["id"], "route_number": best[1]["route_number"], "overlap": round(best[0], 2)}
    return None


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

    annotate_returns(routes, routes_246)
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
