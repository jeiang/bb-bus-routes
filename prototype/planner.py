"""Shared helpers for the prototype: geography, route metadata and journeys."""

import math
import os
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import journey  # noqa: E402  (path has to be set first)

WALK_KMH = 4.8
WALK_RADIUS_M = 900

graph, timetables = journey.load()
STOPS = {stop["stop_id"]: stop for stop in graph["stops"]}
ROUTES = graph["routes"]


def clock(minutes):
    return journey.to_clock(minutes)


def haversine(lat1, lon1, lat2, lon2):
    radius = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def walk_minutes(metres):
    return max(1, int(round(metres / 1000.0 / WALK_KMH * 60)))


def stop_ref(stop_id):
    stop = STOPS[stop_id]
    return {"id": stop_id, "name": stop["name"], "lat": round(stop["lat"], 5), "lon": round(stop["lon"], 5)}


def route_numbers(stop_id):
    numbers = set()
    for route_id in STOPS[stop_id]["routes"]:
        record = timetables.get(route_id)
        if record and record["route_number"]:
            numbers.add(record["route_number"])
    return sorted(numbers)


def nearest(lat, lon, limit=5, radius=WALK_RADIUS_M):
    rows = []
    for stop in graph["stops"]:
        metres = haversine(lat, lon, stop["lat"], stop["lon"])
        if metres <= radius:
            rows.append({**stop_ref(stop["stop_id"]), "metres": int(round(metres)), "minutes": walk_minutes(metres),
                         "parish": stop["parish"], "routes": len(stop["routes"])})
    rows.sort(key=lambda row: row["metres"])
    return rows[:limit]


def headway(record):
    """Median gap between weekday departures, in minutes."""
    times = (record["timetable"].get("transportboard", {}).get("mon_fri")
             or record["timetable"].get("transit246", {}).get("weekday") or [])
    values = sorted(journey.to_minutes(value) for value in times)
    gaps = [b - a for a, b in zip(values, values[1:]) if b - a > 0]
    if not gaps:
        return None
    return int(round(statistics.median(gaps)))


def route_meta(route_id):
    record = timetables[route_id]
    route = ROUTES[route_id]
    return {
        "id": route_id,
        "number": record["route_number"] or "-",
        "from": record["from"],
        "to": record["to"],
        "duration": record["duration_minutes"],
        "headway": headway(record),
        "stops": len(route["stops"]),
        "departures": len(record["timetable"].get("transportboard", {}).get("mon_fri")
                          or record["timetable"].get("transit246", {}).get("weekday") or []),
        "covers": record["path_covers"],
    }


def stop_routes(stop_id, limit=10):
    """What you can reach from this stop without changing buses."""
    rows = []
    for route_id in STOPS[stop_id]["routes"]:
        route, record = ROUTES.get(route_id), timetables.get(route_id)
        if not route or not record or stop_id not in route["stops"]:
            continue
        boarding = route["stops"].index(stop_id)
        if boarding >= len(route["stops"]) - 1:
            continue
        end_id = route["stops"][-1]
        rows.append({
            "route_id": route_id,
            "number": record["route_number"] or "-",
            "to": record["to"],
            "end": stop_ref(end_id),
            "minutes": int(round(route["offsets"][-1] - route["offsets"][boarding])),
            "headway": headway(record),
        })
    rows.sort(key=lambda row: (row["minutes"], row["number"]))
    seen, unique = set(), []
    for row in rows:
        key = (row["number"], row["end"]["id"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    return unique[:limit]


def plan(start_id, goal_id, departure=480, day="weekday"):
    result = journey.search(graph, timetables, start_id, goal_id, departure, day=day)
    if result is None:
        return None
    legs = []
    for leg in result["legs"]:
        item = dict(leg)
        if leg["type"] == "ride":
            route = ROUTES[leg["route_id"]]
            pair = None
            for i, stop_id in enumerate(route["stops"]):
                if STOPS[stop_id]["name"] != leg["from"]:
                    continue
                for j in range(i + 1, len(route["stops"])):
                    if STOPS[route["stops"][j]]["name"] == leg["to"] and round(route["offsets"][j] - route["offsets"][i]) == leg["minutes"]:
                        pair = (i, j)
                        break
                if pair:
                    break
            item["path"] = [stop_ref(stop_id) for stop_id in route["stops"][pair[0]:pair[1] + 1]] if pair else []
            item["headway"] = headway(timetables[leg["route_id"]])
        else:
            item["path"] = [stop_ref(journey.match_stops(graph, leg["from"])[0]["stop_id"]),
                            stop_ref(journey.match_stops(graph, leg["to"])[0]["stop_id"])]
        legs.append(item)
    result["legs"] = legs
    return result
