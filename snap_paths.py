"""Snap a coarse published road path to roads through the stops it calls at.

Transit246 publishes the road a bus follows for every route, but a few lines are
drawn coarsely: route 4 has 134 m between points where the rest of the network
has 26-35 m. For those records this asks OSRM to route through the published
stop sequence and keeps the result as path_snapped, leaving the published path
untouched. An OSRM instance is needed only when this runs, never when the site
is built.

    python3 snap_paths.py [--osrm URL] [--min-spacing 60] [--waypoints 24]
"""

import argparse
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

from common import TIMEOUT_SECONDS, USER_AGENT, timestamp

ROOT = os.path.dirname(os.path.abspath(__file__))
INPUT = os.path.join(ROOT, "data", "routes.json")
DEFAULT_OSRM = "https://router.project-osrm.org"


def decode(encoded):
    points, lat, lon, index = [], 0, 0, 0
    while index < len(encoded):
        deltas = []
        for _ in range(2):
            result, shift = 1, 0
            while True:
                chunk = ord(encoded[index]) - 63 - 1
                index += 1
                result += chunk << shift
                shift += 5
                if chunk < 0x1F:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        points.append((lat / 1e5, lon / 1e5))
    return points


def encode(points):
    encoded, previous_lat, previous_lon = [], 0, 0
    for lat, lon in points:
        ilat, ilon = round(lat * 1e5), round(lon * 1e5)
        for delta in (ilat - previous_lat, ilon - previous_lon):
            value = ~(delta << 1) if delta < 0 else delta << 1
            while value >= 0x20:
                encoded.append(chr((0x20 | (value & 0x1F)) + 63))
                value >>= 5
            encoded.append(chr(value + 63))
        previous_lat, previous_lon = ilat, ilon
    return "".join(encoded)


def metres(first, second):
    radius = 6371000.0
    p1, p2 = math.radians(first[0]), math.radians(second[0])
    dp, dl = p2 - p1, math.radians(second[1] - first[1])
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def spacing(points):
    """Metres between points on average, which is how a coarse line shows itself."""
    if len(points) < 2:
        return 0.0
    return sum(metres(points[i - 1], points[i]) for i in range(1, len(points))) / (len(points) - 1)


def route(osrm, stops, waypoints):
    """The road through these stops, in order, one OSRM call per window of stops."""
    points, pending = [], stops
    while pending:
        window = pending[:waypoints]
        coordinates = ";".join("%.6f,%.6f" % (stop["lon"], stop["lat"]) for stop in window)
        query = urllib.parse.urlencode({"overview": "full", "geometries": "geojson", "continue_straight": "false"})
        url = "%s/route/v1/driving/%s?%s" % (osrm.rstrip("/"), coordinates, query)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                body = json.load(response)
        except (urllib.error.URLError, ValueError) as error:
            raise SystemExit("snap: %s" % error)
        if body.get("code") != "Ok" or not body.get("routes"):
            raise SystemExit("snap: OSRM answered %s" % body.get("code"))
        travelled = [(lat, lon) for lon, lat in body["routes"][0]["geometry"]["coordinates"]]
        # The window's first stop is the previous window's last, so its first point is a duplicate.
        points.extend(travelled if not points else travelled[1:])
        if len(window) >= len(pending):
            break
        pending = pending[len(window) - 1 :]
    return points


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--osrm", default=DEFAULT_OSRM, help="OSRM base URL (default %s)" % DEFAULT_OSRM)
    parser.add_argument("--min-spacing", type=float, default=60.0, help="snap lines with more than this many metres between points")
    parser.add_argument("--waypoints", type=int, default=24, help="stops per OSRM request")
    parser.add_argument("--input", default=INPUT)
    args = parser.parse_args()

    with open(args.input, encoding="utf-8") as handle:
        document = json.load(handle)

    coarse = []
    for entry in document["routes"]:
        entry.pop("path_snapped", None)
        if not entry.get("path") or len(entry.get("stops") or []) < 2:
            continue
        if spacing(decode(entry["path"])) > args.min_spacing:
            coarse.append(entry)
    print("snap: %d of %d routes are coarser than %d m per point" % (len(coarse), len(document["routes"]), args.min_spacing), file=sys.stderr)

    for entry in coarse:
        points = route(args.osrm, entry["stops"], args.waypoints)
        entry["path_snapped"] = encode(points)
        worst = max(min(metres((stop["lat"], stop["lon"]), point) for point in points) for stop in entry["stops"])
        print(
            "  %s %s: %d -> %d points, %.0f m per point, furthest stop %.0f m"
            % (entry["route_number"], entry["id"], len(decode(entry["path"])), len(points), spacing(points), worst),
            file=sys.stderr,
        )

    document["snapped_at"] = timestamp()
    with open(args.input, "w", encoding="utf-8") as handle:
        json.dump(document, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    print("snap: wrote %s" % args.input, file=sys.stderr)


if __name__ == "__main__":
    main()
