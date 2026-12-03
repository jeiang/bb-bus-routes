"""Plan a stop-to-stop journey from data/graph.json and data/routes.json.

One ride per round: each round boards the next departure that the current
arrivals allow, then walks at most one hop to a nearby stop. Arrival at a stop
further along a route is the route's published departure plus its offset, which
scales the route's published end-to-end duration onto measured stop distances.
That makes times estimates past the origin terminal, so every leg says where its
departure came from.
"""

import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
GRAPH = os.path.join(ROOT, "data", "graph.json")
ROUTES = os.path.join(ROOT, "data", "routes.json")

DAYS = {"weekday": ("mon_fri", "weekday"), "saturday": ("saturday", "saturday"), "sunday": ("sunday", "sunday_holidays")}
MAX_RIDES = 3


def normalize(value):
    """Lower case, apostrophes dropped and other punctuation flattened, so "St. Lucy" matches "St Lucy"."""
    return re.sub(r"[^a-z0-9]+", " ", value.lower().replace("'", "").replace("\u2019", "")).strip()


def load(graph_path=GRAPH, routes_path=ROUTES):
    with open(graph_path, encoding="utf-8") as handle:
        graph = json.load(handle)
    with open(routes_path, encoding="utf-8") as handle:
        timetables = {route["id"]: route for route in json.load(handle)["routes"]}
    return graph, timetables


def match_stops(graph, query, limit=5):
    """Stops whose name matches the query, exact matches first."""
    wanted = normalize(query)
    exact = [stop for stop in graph["stops"] if normalize(stop["name"]) == wanted]
    if exact:
        return exact[:limit]
    partial = [stop for stop in graph["stops"] if wanted in normalize(stop["name"])]
    # Shortest name first: "Bridgetown" should prefer "Bridgetown" over "Harts Street, Bridgetown, ...".
    partial.sort(key=lambda stop: (len(stop["name"]), stop["name"]))
    return partial[:limit]


def to_minutes(value):
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


def to_clock(total):
    hours, minutes = divmod(int(round(total)) % (24 * 60), 60)
    return "%02d:%02d" % (hours, minutes)


def departures(route, day, schedule):
    """Published departure times from the route's origin, and which source supplied them."""
    first, second = DAYS[day]
    timetable = route.get("timetable", {})
    if schedule in ("auto", "transportboard"):
        times = timetable.get("transportboard", {}).get(first) or []
        if times:
            return sorted(to_minutes(value) for value in times), "transportboard"
    if schedule in ("auto", "transit246"):
        times = timetable.get("transit246", {}).get(second) or []
        if times:
            return sorted(to_minutes(value) for value in times), "transit246"
    return [], None


LAYOVER_MINUTES = 5


def shift_timetable(timetable, minutes):
    shifted = {}
    for source, days in timetable.items():
        shifted[source] = {day: [to_clock(to_minutes(value) + minutes) for value in times] for day, times in days.items()}
    return shifted


def inferred_routes(routes, timetables, layover=LAYOVER_MINUTES):
    """The trip back for a one-way record that has evidence: the same roads reversed.

    A vehicle that reaches its far terminal has to come back, so the return is the
    recorded path reversed, departing the far end after the route's own duration
    plus a turnaround. Only records with recorded evidence get one.
    """
    extra_routes, extra_timetables = {}, {}
    for route_id, route in routes.items():
        info = timetables.get(route_id) or {}
        if info.get("return_kind") != "none" or not info.get("return_evidence"):
            continue
        if len(route["stops"]) < 2:
            continue
        duration = route["duration_minutes"]
        reversed_route = dict(route)
        reversed_route["stops"] = list(reversed(route["stops"]))
        reversed_route["offsets"] = [round(duration - offset, 1) for offset in reversed(route["offsets"])]
        extra_routes[route_id + "#return"] = reversed_route
        extra_timetables[route_id + "#return"] = {
            "timetable": shift_timetable(info.get("timetable") or {}, duration + layover),
            "return_kind": "inferred",
            "return_evidence": info.get("return_evidence"),
        }
    return extra_routes, extra_timetables


def next_departure(times, ready, horizon=240):
    """First departure at or after ready within the horizon, allowing for a timetable past midnight."""
    best = None
    for value in times:
        for candidate in (value, value + 24 * 60):
            if ready <= candidate <= ready + horizon and (best is None or candidate < best):
                best = candidate
    return best


def search(graph, timetables, start, goal, departure, day="weekday", max_rides=MAX_RIDES, schedule="auto", inferred=False):
    """Earliest arrival from stop id start to stop id goal, leaving at departure minutes."""
    routes = graph["routes"]
    if inferred:
        extra_routes, extra_timetables = inferred_routes(routes, timetables)
        routes = dict(routes, **extra_routes)
        timetables = dict(timetables, **extra_timetables)
    names = {stop["stop_id"]: stop["name"] for stop in graph["stops"]}
    walk = {stop["stop_id"]: stop["walk"] for stop in graph["stops"]}
    labels = {start: {"time": departure, "leg": None, "previous": None, "last_ride": None}}

    def relax(stop_id, time, leg, previous, last_ride):
        current = labels.get(stop_id)
        if current is not None and current["time"] <= time:
            return False
        labels[stop_id] = {"time": time, "leg": leg, "previous": previous, "last_ride": last_ride}
        return True

    def walk_from(stop_ids):
        improved = set()
        for stop_id in stop_ids:
            if stop_id not in labels:
                continue
            leave = labels[stop_id]["time"]
            for neighbour, metres, minutes in walk.get(stop_id, []):
                if relax(
                    neighbour,
                    leave + minutes,
                    {"type": "walk", "from": names.get(stop_id), "to": names.get(neighbour), "minutes": minutes, "metres": metres},
                    stop_id,
                    labels[stop_id]["last_ride"],
                ):
                    improved.add(neighbour)
        return improved

    walk_from([start])

    for _ in range(max_rides):
        snapshot = {stop_id: label["time"] for stop_id, label in labels.items()}
        improved = set()
        for route_id, route in routes.items():
            times, _source = departures(timetables.get(route_id, {}), day, schedule)
            if not times:
                continue
            stops, offsets = route["stops"], route["offsets"]
            for boarding, stop_id in enumerate(stops):
                if stop_id not in snapshot:
                    continue
                # Two records of one route number are the same service, so boarding the other is not a change.
                # An inferred return leg is the exception: it is the same vehicle coming back.
                if labels[stop_id]["last_ride"] == route["route_number"] and "#" not in route_id:
                    continue
                origin_departure = next_departure(times, snapshot[stop_id] - offsets[boarding])
                if origin_departure is None:
                    continue
                boarded = origin_departure + offsets[boarding]
                for alighting in range(boarding + 1, len(stops)):
                    arrival = origin_departure + offsets[alighting]
                    if relax(
                        stops[alighting],
                        arrival,
                        {
                            "type": "ride",
                            "route_id": route_id,
                            "route_number": route["route_number"],
                            "from": names.get(stop_id),
                            "to": names.get(stops[alighting]),
                            "depart": to_clock(boarded),
                            "arrive": to_clock(arrival),
                            "minutes": round(arrival - boarded),
                            "inferred": "#" in route_id,
                        },
                        stop_id,
                        route["route_number"],
                    ):
                        improved.add(stops[alighting])
        if not improved:
            break
        walk_from(improved)

    if goal not in labels:
        return None
    return build_journey(labels, goal, departure)


def build_journey(labels, goal, departure):
    legs = []
    stop_id = goal
    while labels[stop_id]["previous"] is not None:
        legs.append(labels[stop_id]["leg"])
        stop_id = labels[stop_id]["previous"]
    legs.reverse()
    arrival = labels[goal]["time"]
    return {
        "depart": to_clock(departure),
        "arrive": to_clock(arrival),
        "minutes": round(arrival - departure),
        "rides": sum(1 for leg in legs if leg["type"] == "ride"),
        "legs": legs,
    }


def render(journey):
    for leg in journey["legs"]:
        if leg["type"] == "walk":
            print("   walk   %-38s → %-30s %3d min" % (leg["from"][:38], leg["to"][:30], leg["minutes"]))
        else:
            print(
                "   %-6s %-38s → %-30s %3d min  (%s → %s)%s"
                % (
                    leg["route_number"],
                    leg["from"][:38],
                    leg["to"][:30],
                    leg["minutes"],
                    leg["depart"],
                    leg["arrive"],
                    "  inferred" if leg.get("inferred") else "",
                )
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from", dest="start", required=True, help="boarding stop name")
    parser.add_argument("--to", dest="goal", required=True, help="alighting stop name")
    parser.add_argument("--time", default=None, help="leaving time, HH:MM (default now)")
    parser.add_argument("--day", default=None, choices=sorted(DAYS), help="day type (default today)")
    parser.add_argument("--max-rides", type=int, default=MAX_RIDES)
    parser.add_argument("--schedule", default="auto", choices=("auto", "transportboard", "transit246"))
    parser.add_argument("--graph", default=GRAPH)
    parser.add_argument("--routes", default=ROUTES)
    parser.add_argument("--json", action="store_true", help="print machine readable output")
    parser.add_argument("--allow-inferred-reverse", action="store_true", help="let a one-way record with evidence run back")
    args = parser.parse_args()

    graph, timetables = load(args.graph, args.routes)
    starts, goals = match_stops(graph, args.start), match_stops(graph, args.goal)
    if not starts or not goals:
        print("no stop matches --%s" % ("from" if not starts else "to"), file=sys.stderr)
        return 1

    import datetime

    now = datetime.datetime.now()
    departure = to_minutes(args.time) if args.time else now.hour * 60 + now.minute
    day = args.day or ("sunday" if now.weekday() == 6 else "saturday" if now.weekday() == 5 else "weekday")

    journeys = []
    for start in starts:
        for goal in goals:
            if start["stop_id"] == goal["stop_id"]:
                continue
            found = search(
                graph,
                timetables,
                start["stop_id"],
                goal["stop_id"],
                departure,
                day,
                args.max_rides,
                args.schedule,
                args.allow_inferred_reverse,
            )
            if found:
                journeys.append(dict(found, from_stop=start["name"], to_stop=goal["name"]))
    journeys.sort(key=lambda found: (found["minutes"], found["rides"]))

    if args.json:
        print(json.dumps({"query": {"from": args.start, "to": args.goal, "day": day, "leaving": to_clock(departure)}, "journeys": journeys[:10]}, indent=2))
        return 0

    if not journeys:
        print("No journey from %s to %s leaving %s on %s." % (args.start, args.goal, to_clock(departure), day))
        return 0

    for found in journeys[:3]:
        print("\n%s → %s, %s, leaving %s" % (found["from_stop"], found["to_stop"], day, to_clock(departure)))
        print("arrive %s (%d min, %d ride%s)" % (found["arrive"], found["minutes"], found["rides"], "" if found["rides"] == 1 else "s"))
        render(found)
    return 0


if __name__ == "__main__":
    sys.exit(main())
