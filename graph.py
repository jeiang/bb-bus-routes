"""Build the transfer graph from data/routes.json into data/graph.json.

Stops are nodes. Consecutive stops on a route are ride edges, and stops within
walking distance of each other are walk edges, so a change can happen across the
street rather than only at the same kerb. Each route also carries a time offset
per stop, scaling the route's published end-to-end duration onto its measured
stop distances, which is what turns a timetable of terminal departures into
arrival times further along the route.

Transit246 stop paths sometimes stop short of the terminal the route is named
for. Before any of that, such a path is completed when the terminal exists as a
stop and another record of the same route number calls there; a terminal already
reached under a slightly different name is recorded as reached rather than
duplicated. Anything else is reported as unavailable instead of invented.
"""

import argparse
import json
import math
import os
import sys

from common import timestamp, write_json
from crossref import normalize_endpoint

ROOT = os.path.dirname(os.path.abspath(__file__))
INPUT = os.path.join(ROOT, "data", "routes.json")
OUTPUT = os.path.join(ROOT, "data", "graph.json")

EARTH_RADIUS_KM = 6371.0088
WALK_METRES = 400
WALK_KMH = 4.8
BUS_KMH = 20.0


def haversine_km(first, second):
    lat1, lon1, lat2, lon2 = map(math.radians, (first["lat"], first["lon"], second["lat"], second["lon"]))
    delta_lat, delta_lon = lat2 - lat1, lon2 - lon1
    a = math.sin(delta_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def stop_index(routes):
    """stop_id -> stop details plus the ids of the routes that call there."""
    index = {}
    for route in routes:
        for stop in route["stops"]:
            stop_id = stop.get("stop_id")
            if stop_id is None:
                continue
            entry = index.setdefault(
                stop_id,
                {
                    "stop_id": stop_id,
                    "name": stop["name"],
                    "parish": stop["parish"],
                    "lat": stop["lat"],
                    "lon": stop["lon"],
                    "routes": set(),
                },
            )
            entry["routes"].add(route["id"])
    return index


def walk_neighbours(stops, radius_metres, speed_kmh):
    """Stop id -> [[stop_id, metres, minutes], ...] for every stop within walking distance."""
    minutes_per_metre = 60 / (speed_kmh * 1000)
    neighbours = {stop["stop_id"]: [] for stop in stops}
    for position, first in enumerate(stops):
        for second in stops[position + 1 :]:
            metres = haversine_km(first, second) * 1000
            if metres > radius_metres:
                continue
            minutes = max(1, round(metres * minutes_per_metre))
            neighbours[first["stop_id"]].append([second["stop_id"], round(metres), minutes])
            neighbours[second["stop_id"]].append([first["stop_id"], round(metres), minutes])
    for entries in neighbours.values():
        entries.sort(key=lambda entry: entry[1])
    return neighbours


def clusters(stops, neighbours):
    """Group stops around walking-distance seeds, so a junction is one place for display."""
    cluster_of = {}
    cluster_id = 0
    for stop in stops:
        stop_id = stop["stop_id"]
        if stop_id in cluster_of:
            continue
        cluster_id += 1
        cluster_of[stop_id] = cluster_id
        for neighbour, _, _ in neighbours[stop_id]:
            cluster_of.setdefault(neighbour, cluster_id)
    return cluster_of


def names_match(left, right):
    """Terminal names agree when equal or when one continues the other as a word."""
    return left == right or left.startswith(right + " ") or right.startswith(left + " ")


def complete_end(terminal, end_stop, path_stops, candidates, cluster_of, numbers_at_stop, route_number):
    """Decide whether the named terminal is reached, and what to add if it is not."""
    if end_stop is None:
        return {"reached": False, "reason": "no path"}, None
    wanted = normalize_endpoint(terminal)
    if names_match(normalize_endpoint(end_stop["name"]), wanted):
        return {"reached": True, "how": "exact", "stop": end_stop["name"]}, None
    # The path may run past the named terminus; then the stop is on it, not missing from it.
    for stop in path_stops:
        if names_match(normalize_endpoint(stop["name"]), wanted):
            return {"reached": True, "how": "on_path", "stop": stop["name"]}, None
    cluster = cluster_of.get(end_stop["stop_id"])
    for stop in candidates:
        if cluster_of.get(stop["stop_id"]) == cluster:
            return {"reached": True, "how": "cluster", "stop": stop["name"]}, None
    # Only extend along the same service, otherwise the added stop is a guess.
    corroborated = [stop for stop in candidates if route_number in numbers_at_stop.get(stop["stop_id"], set())]
    if corroborated:
        nearest = min(corroborated, key=lambda stop: haversine_km(end_stop, stop))
        return {"reached": True, "how": "appended", "stop": nearest["name"], "stop_id": nearest["stop_id"]}, nearest
    if candidates:
        return {"reached": False, "reason": "no record of this service calls there"}, None
    return {"reached": False, "reason": "no such stop"}, None


def complete_path(route, path, stop_by_id, named, cluster_of, numbers_at_stop):
    """Fill in a terminal the path stops short of, plus a verdict for each end."""
    candidates_for = {}
    for terminal in (route["from"], route["to"]):
        wanted = normalize_endpoint(terminal)
        candidates_for[terminal] = [stop for stop, name in named if names_match(name, wanted)]

    path_stops = [stop_by_id[stop_id] for stop_id in path]
    start_stop = path_stops[0] if path_stops else None
    end_stop = path_stops[-1] if path_stops else None
    origin, prepend = complete_end(route["from"], start_stop, path_stops, candidates_for[route["from"]], cluster_of, numbers_at_stop, route["route_number"])
    destination, append = complete_end(route["to"], end_stop, path_stops, candidates_for[route["to"]], cluster_of, numbers_at_stop, route["route_number"])

    path = list(path)
    if append is not None and append["stop_id"] not in path:
        path.append(append["stop_id"])
    if prepend is not None and prepend["stop_id"] not in path:
        path.insert(0, prepend["stop_id"])
    return path, {"from": origin, "to": destination}


def route_profile(route, stops, bus_kmh):
    """Stop ids, cumulative minutes from the origin, and the distance they were scaled from."""
    cumulative = [0.0]
    for first, second in zip(stops, stops[1:]):
        cumulative.append(cumulative[-1] + haversine_km(first, second))
    distance = cumulative[-1] if cumulative else 0.0
    duration = route.get("duration_minutes")
    if not duration:
        duration = distance / bus_kmh * 60
    offsets = [round(duration * travelled / distance, 1) if distance else 0.0 for travelled in cumulative]
    return {
        "route_number": route["route_number"],
        "from": route["from"],
        "to": route["to"],
        "stops": [stop["stop_id"] for stop in stops],
        "offsets": offsets,
        "distance_km": round(distance, 2),
        "duration_minutes": round(duration, 1),
        "duration_from_source": route.get("duration_minutes") is not None,
    }


def components(routes):
    """Groups of stop ids reachable from each other by riding without a change."""
    parent = {}

    def find(node):
        parent.setdefault(node, node)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    def union(left, right):
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[left_root] = right_root

    for route in routes:
        ids = [stop["stop_id"] for stop in route["stops"] if stop.get("stop_id") is not None]
        for left, right in zip(ids, ids[1:]):
            union(left, right)

    groups = {}
    for node in parent:
        groups.setdefault(find(node), []).append(node)
    return sorted(groups.values(), key=len, reverse=True)


def build(routes, walk_metres=WALK_METRES, walk_kmh=WALK_KMH, bus_kmh=BUS_KMH):
    index = stop_index(routes)
    stops = sorted(index.values(), key=lambda entry: (entry["name"], entry["stop_id"]))
    stop_by_id = {stop["stop_id"]: stop for stop in stops}
    named = [(stop, normalize_endpoint(stop["name"])) for stop in stops]
    neighbours = walk_neighbours(stops, walk_metres, walk_kmh)
    cluster_of = clusters(stops, neighbours)
    groups = components(routes)

    numbers_at_stop = {}
    for route in routes:
        for stop in route["stops"]:
            if stop.get("stop_id") is not None:
                numbers_at_stop.setdefault(stop["stop_id"], set()).add(route["route_number"])

    profiles = {}
    repairs = []
    for route in routes:
        raw_path = [stop["stop_id"] for stop in route["stops"] if stop.get("stop_id") is not None]
        path, terminals = complete_path(route, raw_path, stop_by_id, named, cluster_of, numbers_at_stop)
        profiles[route["id"]] = route_profile(route, [stop_by_id[stop_id] for stop_id in path], bus_kmh)
        profiles[route["id"]]["terminals"] = terminals
        for side, verdict in terminals.items():
            if verdict.get("how") in ("appended", "cluster") or not verdict["reached"]:
                repairs.append({"route_id": route["id"], "terminal": side, **verdict})

    reached = sum(1 for repair in repairs if repair["reached"])
    return {
        "generated_at": timestamp(),
        "walk": {"radius_metres": walk_metres, "speed_kmh": walk_kmh, "bus_kmh": bus_kmh},
        "stop_count": len(index),
        "route_count": len(routes),
        "interchange_count": sum(1 for stop in index.values() if len(stop["routes"]) > 1),
        "cluster_count": len(set(cluster_of.values())),
        "routes_without_stops": sorted(route["id"] for route in routes if not route["stops"]),
        "terminals": {
            "appended": sum(1 for repair in repairs if repair.get("how") == "appended"),
            "reached_under_another_name": sum(1 for repair in repairs if repair.get("how") == "cluster"),
            "unavailable": sum(1 for repair in repairs if not repair["reached"]),
            "reached": reached,
            "details": repairs,
        },
        "components": [
            {
                "stop_count": len(group),
                "route_count": len({route for stop_id in group for route in index[stop_id]["routes"]}),
                "stops": sorted(group)[:10],
                "routes": sorted({route for stop_id in group for route in index[stop_id]["routes"]})[:10],
            }
            for group in groups
        ],
        "stops": [
            dict(
                stop,
                routes=sorted(stop["routes"]),
                walk=[entry for entry in neighbours[stop["stop_id"]]],
                cluster_id=cluster_of.get(stop["stop_id"]),
            )
            for stop in stops
        ],
        "routes": profiles,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=INPUT)
    parser.add_argument("--output", default=OUTPUT)
    parser.add_argument("--walk-metres", type=int, default=WALK_METRES, help="walking transfer radius")
    parser.add_argument("--walk-kmh", type=float, default=WALK_KMH, help="walking speed")
    parser.add_argument("--bus-kmh", type=float, default=BUS_KMH, help="fallback speed for routes without a duration")
    args = parser.parse_args()

    with open(args.input, encoding="utf-8") as handle:
        routes = json.load(handle)["routes"]

    graph = build(routes, args.walk_metres, args.walk_kmh, args.bus_kmh)
    write_json(args.output, graph)
    print(
        "graph: %d stops, %d routes, %d interchanges, %d clusters, %d components; terminals appended %d, "
        "reached by another name %d, unavailable %d"
        % (
            graph["stop_count"],
            graph["route_count"],
            graph["interchange_count"],
            graph["cluster_count"],
            len(graph["components"]),
            graph["terminals"]["appended"],
            graph["terminals"]["reached_under_another_name"],
            graph["terminals"]["unavailable"],
        ),
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
