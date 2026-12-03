"""Build the transfer graph from data/routes.json into data/graph.json.

Stops are nodes and every consecutive pair on a route is an edge, so a route's
stop path connects its stops into one component. Interchanges fall out of the
same index: a stop served by more than one route is where a transfer can happen.
"""

import argparse
import json
import os
import sys

from common import timestamp, write_json

ROOT = os.path.dirname(os.path.abspath(__file__))
INPUT = os.path.join(ROOT, "data", "routes.json")
OUTPUT = os.path.join(ROOT, "data", "graph.json")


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


def components(routes):
    """Groups of stop ids reachable from each other without leaving a vehicle."""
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


def build(routes):
    index = stop_index(routes)
    groups = components(routes)
    routes_by_id = {route["id"]: route for route in routes}
    return {
        "generated_at": timestamp(),
        "stop_count": len(index),
        "route_count": len(routes),
        "interchange_count": sum(1 for stop in index.values() if len(stop["routes"]) > 1),
        "routes_without_stops": sorted(route["id"] for route in routes if not route["stops"]),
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
            dict(stop, routes=sorted(stop["routes"]))
            for stop in sorted(index.values(), key=lambda entry: (entry["name"], entry["stop_id"]))
        ],
        "routes": {
            route_id: {
                "route_number": route["route_number"],
                "from": route["from"],
                "to": route["to"],
                "stops": [stop["stop_id"] for stop in route["stops"] if stop.get("stop_id") is not None],
            }
            for route_id, route in routes_by_id.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=INPUT)
    parser.add_argument("--output", default=OUTPUT)
    args = parser.parse_args()

    with open(args.input, encoding="utf-8") as handle:
        routes = json.load(handle)["routes"]

    graph = build(routes)
    write_json(args.output, graph)
    print(
        "graph: %d stops, %d routes, %d interchanges, %d components, %d routes without stops"
        % (
            graph["stop_count"],
            graph["route_count"],
            graph["interchange_count"],
            len(graph["components"]),
            len(graph["routes_without_stops"]),
        ),
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
