"""Answer stop-to-stop questions from data/graph.json.

Topology only for now: breadth-first search over route records, so a journey is a
chain of legs with a change at each shared stop. Options are ordered by number of
changes, then by stops travelled; times are not considered yet.
"""

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
GRAPH = os.path.join(ROOT, "data", "graph.json")
MAX_TRANSFERS = 3
RESULT_LIMIT = 10


def load(path=GRAPH):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def match_stops(graph, query, limit=5):
    """Stops whose name matches the query, exact matches first."""
    wanted = query.strip().lower()
    exact = [stop for stop in graph["stops"] if stop["name"].lower() == wanted]
    if exact:
        return exact[:limit]
    return [stop for stop in graph["stops"] if wanted in stop["name"].lower()][:limit]


def indexes(graph):
    place = {route_id: {stop_id: index for index, stop_id in enumerate(route["stops"])} for route_id, route in graph["routes"].items()}
    serving = {}
    for route_id, route in graph["routes"].items():
        for stop_id in route["stops"]:
            serving.setdefault(stop_id, []).append(route_id)
    names = {stop["stop_id"]: stop["name"] for stop in graph["stops"]}
    return place, serving, names


def search(graph, start, goal, max_transfers=MAX_TRANSFERS, limit=RESULT_LIMIT, context=None):
    """Journeys from stop id start to stop id goal, fewest changes first."""
    place, serving, names = context if context else indexes(graph)
    routes = graph["routes"]
    if start == goal:
        return []

    frontier = [(route_id, place[route_id][start], ()) for route_id in serving.get(start, [])]
    seen = {}
    for route_id, board, _ in frontier:
        seen[route_id] = 0

    for level in range(max_transfers + 1):
        found = []
        next_frontier = []
        for route_id, board, chain in frontier:
            route_stops = routes[route_id]["stops"]
            goal_at = place[route_id].get(goal)
            if goal_at is not None and goal_at > board:
                found.append((chain + ((route_id, board, goal_at),), level))
                continue
            if level == max_transfers:
                continue
            for position in range(board + 1, len(route_stops)):
                stop_id = route_stops[position]
                for next_id in serving.get(stop_id, []):
                    if next_id == route_id:
                        continue
                    # Two records of one route number are the same service, so boarding the other is not a change.
                    if routes[next_id]["route_number"] == routes[route_id]["route_number"]:
                        continue
                    if seen.get(next_id, max_transfers + 1) <= level + 1:
                        continue
                    seen[next_id] = level + 1
                    next_frontier.append((next_id, place[next_id][stop_id], chain + ((route_id, board, position),)))
        if found:
            return [_journey(graph, names, chain, changes) for chain, changes in sorted(found, key=lambda item: _total(item[0]))[:limit]]
        frontier = next_frontier
    return []


def _total(chain):
    return sum(alight - board for _, board, alight in chain)


def _journey(graph, names, chain, changes):
    legs = []
    for route_id, board, alight in chain:
        route = graph["routes"][route_id]
        legs.append(
            {
                "route_id": route_id,
                "route_number": route["route_number"],
                "from": names.get(route["stops"][board], str(route["stops"][board])),
                "to": names.get(route["stops"][alight], str(route["stops"][alight])),
                "stops": alight - board,
            }
        )
    return {"changes": changes, "stops": _total(chain), "legs": legs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from", dest="start", required=True, help="boarding stop name")
    parser.add_argument("--to", dest="goal", required=True, help="alighting stop name")
    parser.add_argument("--graph", default=GRAPH)
    parser.add_argument("--max-transfers", type=int, default=MAX_TRANSFERS)
    parser.add_argument("--json", action="store_true", help="print machine readable output")
    args = parser.parse_args()

    graph = load(args.graph)
    starts, goals = match_stops(graph, args.start), match_stops(graph, args.goal)
    if not starts or not goals:
        side = "from" if not starts else "to"
        print("no stop matches --%s" % side, file=sys.stderr)
        return 1

    context = indexes(graph)
    journeys = []
    for start in starts:
        for goal in goals:
            if start["stop_id"] == goal["stop_id"]:
                continue
            for journey in search(graph, start["stop_id"], goal["stop_id"], args.max_transfers, context=context):
                journeys.append(dict(journey, from_stop=start["name"], to_stop=goal["name"]))
    journeys.sort(key=lambda journey: (journey["changes"], journey["stops"]))

    if args.json:
        print(json.dumps({"query": {"from": args.start, "to": args.goal}, "journeys": journeys[:10]}, indent=2))
        return 0

    if not journeys:
        print("No connection from %s to %s within %d changes." % (args.start, args.goal, args.max_transfers))
        return 0

    print("%s → %s" % (journeys[0]["from_stop"], journeys[0]["to_stop"]))
    for index, journey in enumerate(journeys[:10], 1):
        changes = "no change" if journey["changes"] == 0 else "%d change%s" % (journey["changes"], "" if journey["changes"] == 1 else "s")
        print("\n%d. %s, %d stops" % (index, changes, journey["stops"]))
        for leg in journey["legs"]:
            print("   %-6s %-38s → %-30s %3d stop%s" % (leg["route_number"], leg["from"][:38], leg["to"][:30], leg["stops"], "" if leg["stops"] == 1 else "s"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
