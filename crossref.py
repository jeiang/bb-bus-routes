"""Cross-reference the two sources into data/crossref.json.

Route numbers are the identity. Within one number the records are paired
greedily by timetable overlap, because Transit246 names a route's arrival by its
last stop ("Massiah Street") where Transport Board names the terminus
("Bowmanston"), so endpoint text alone cannot pair them.
"""

import argparse
import json
import os
import re
import sys

from common import timestamp, write_json

ROOT = os.path.dirname(os.path.abspath(__file__))
TB_INPUT = os.path.join(ROOT, "data", "transportboard.json")
T246_INPUT = os.path.join(ROOT, "data", "transit246.json")
OUTPUT = os.path.join(ROOT, "data", "crossref.json")

DAYS = (("mon_fri", "weekday"), ("saturday", "saturday"), ("sunday", "sunday_holidays"))
MATCH_THRESHOLD = 0.5
END_MARKERS = ("bus terminal", "sub terminal", "bus station", "terminal", "depot", "station")


def normalize_number(value):
    """Upper case, single spaced, with Transit246's reverse-direction suffix removed."""
    number = re.sub(r"\s+", " ", (value or "").strip().upper())
    return number[:-2] if number.endswith("-R") else number


def normalize_endpoint(value):
    endpoint = re.sub(r"[^a-z0-9 ]+", " ", (value or "").lower())
    for marker in END_MARKERS:
        endpoint = endpoint.replace(marker, " ")
    return re.sub(r"\s+", " ", endpoint).strip()


def jaccard(left, right):
    left, right = set(left), set(right)
    if not left and not right:
        return 1.0
    return len(left & right) / len(left | right)


def score(tb_route, route_246):
    return sum(jaccard(tb_route["timetable"].get(tb_day, []), route_246["timetable"].get(day_246, [])) for tb_day, day_246 in DAYS) / len(DAYS)


def day_comparison(tb_route, route_246):
    comparison = {}
    for tb_day, day_246 in DAYS:
        left = tb_route["timetable"].get(tb_day, [])
        right = route_246["timetable"].get(day_246, [])
        comparison[tb_day] = {
            "transportboard": len(left),
            "transit246": len(right),
            "shared": len(set(left) & set(right)),
            "only_transportboard": sorted(set(left) - set(right)),
            "only_transit246": sorted(set(right) - set(left)),
        }
    return comparison


def stop_names(route_246):
    return [normalize_endpoint(stop["name"]) for stop in route_246["stops"]]


def evidence(tb_route, route_246):
    """How Transport Board's endpoints line up with this route's first and last stop."""
    names = stop_names(route_246)
    if not names:
        return "none"
    departure = normalize_endpoint(tb_route["from"])
    arrival = normalize_endpoint(tb_route["to"])
    if departure == names[0] and arrival == names[-1]:
        return "same"
    if departure == names[-1] and arrival == names[0]:
        return "reversed"
    if departure in (names[0], names[-1]):
        return "departure"
    if arrival in (names[0], names[-1]):
        return "arrival"
    return "none"


# Each pass claims the strongest remaining evidence, so a pair's basis says why it was paired.
PASSES = (
    ("endpoints", ("same",), 0.0),
    ("schedule", (), 0.9),
    ("partial endpoints", ("departure", "arrival"), 0.0),
    ("weak schedule", (), MATCH_THRESHOLD),
)


def candidates(tb_routes, routes_246):
    by_number = {}
    for route in routes_246:
        by_number.setdefault(normalize_number(route["route_number"]), []).append(route)
    pairs = []
    for tb_route in tb_routes:
        for route_246 in by_number.get(normalize_number(tb_route["route_number"]), []):
            pairs.append((score(tb_route, route_246), evidence(tb_route, route_246), tb_route, route_246))
    return sorted(pairs, key=lambda pair: (-pair[0], pair[3]["slug"]))


def match(tb_routes, routes_246):
    pairs = candidates(tb_routes, routes_246)
    matched, used_tb, used_246 = [], set(), set()
    for basis, kinds, minimum in PASSES:
        for value, kind, tb_route, route_246 in pairs:
            if tb_route["bus_id"] in used_tb or route_246["slug"] in used_246:
                continue
            if kinds and kind not in kinds:
                continue
            if value < minimum:
                continue
            used_tb.add(tb_route["bus_id"])
            used_246.add(route_246["slug"])
            matched.append(
                {
                    "route_number": normalize_number(tb_route["route_number"]),
                    "basis": basis,
                    "endpoint_evidence": kind,
                    "score": round(value, 3),
                    "transportboard": {
                        "bus_id": tb_route["bus_id"],
                        "from": tb_route["from"],
                        "to": tb_route["to"],
                    },
                    "transit246": {
                        "slug": route_246["slug"],
                        "from": route_246["from"],
                        "to": route_246["to"],
                        "route_number_in_source": route_246["route_number"],
                    },
                    "days": day_comparison(tb_route, route_246),
                }
            )
    unmatched_tb = [route for route in tb_routes if route["bus_id"] not in used_tb]
    unmatched_246 = [route for route in routes_246 if route["slug"] not in used_246]
    weak = [(value, tb_route, route_246) for value, kind, tb_route, route_246 in pairs if value < MATCH_THRESHOLD][:50]
    return matched, unmatched_tb, unmatched_246, weak


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=OUTPUT)
    args = parser.parse_args()

    with open(TB_INPUT, encoding="utf-8") as handle:
        tb_routes = json.load(handle)["routes"]
    with open(T246_INPUT, encoding="utf-8") as handle:
        routes_246 = json.load(handle)["routes"]

    matched, unmatched_tb, unmatched_246, weak = match(tb_routes, routes_246)

    exact = [m for m in matched if all(d["shared"] == d["transportboard"] == d["transit246"] for d in m["days"].values())]
    report = {
        "generated_at": timestamp(),
        "sources": {"transportboard": TB_INPUT, "transit246": T246_INPUT},
        "threshold": MATCH_THRESHOLD,
        "summary": {
            "transportboard_routes": len(tb_routes),
            "transit246_routes": len(routes_246),
            "matched": len(matched),
            "matched_with_identical_timetables": len(exact),
            "transportboard_unmatched": len(unmatched_tb),
            "transit246_unmatched": len(unmatched_246),
        },
        "matches": matched,
        "unmatched_transportboard": [
            {"bus_id": r["bus_id"], "route_number": r["route_number"], "from": r["from"], "to": r["to"]} for r in unmatched_tb
        ],
        "unmatched_transit246": [
            {
                "slug": r["slug"],
                "route_number": r["route_number"],
                "from": r["from"],
                "to": r["to"],
                "has_timetable": bool(any(r["timetable"].values())),
            }
            for r in unmatched_246
        ],
        "weak_candidates": [
            {
                "score": round(value, 3),
                "bus_id": tb_route["bus_id"],
                "slug": route_246["slug"],
                "route_number": normalize_number(tb_route["route_number"]),
            }
            for value, tb_route, route_246 in weak[:50]
        ],
    }
    write_json(args.output, report)

    print("matched %d (%d with identical timetables), tb unmatched %d, t246 unmatched %d"
          % (len(matched), len(exact), len(unmatched_tb), len(unmatched_246)), file=sys.stderr)


if __name__ == "__main__":
    main()
