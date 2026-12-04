"""Scrape Transit246 routes, timetables and road paths into data/transit246.json.

The /routes listing paginates 30 route pages at a time; each route page carries
a three column timetable, a BusTrip JSON-LD block with every stop and its
coordinates, a map whose markers hold the road the bus follows, and links to the
return route and a PDF timetable.
"""

import argparse
import html
import json
import os
import re
import sys

from common import fetch, text, timestamp, write_json

INDEX = "https://transit246.com/routes"
SLUG = r"([a-z0-9-]+)"
ROUTE_LINK = re.compile(r'href="/routes/' + SLUG + r'"')
JSON_LD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
TH = re.compile(r'<th scope="col"[^>]*>(.*?)</th>', re.S)
ROW = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S)
CELL = re.compile(r"<td\b[^>]*>(.*?)</td>", re.S)
CLOCK = re.compile(r'datetime="([0-9:]+)"')
MARKERS = re.compile(r'data-markers="([^"]*)"')
OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "transit246.json")
MAX_PAGES = 60


def key(label):
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", label.lower())).strip("_")


def route_slugs(page):
    return ROUTE_LINK.findall(page)


def collect_slugs():
    slugs, page_number = [], 1
    while page_number <= MAX_PAGES:
        page = fetch(INDEX if page_number == 1 else "%s?page=%d" % (INDEX, page_number))
        found = [s for s in route_slugs(page) if s not in slugs]
        if not found:
            break
        slugs.extend(found)
        print("  listing page %d: %d new routes" % (page_number, len(found)), file=sys.stderr)
        page_number += 1
    return slugs


def bus_trip(page):
    for raw in JSON_LD.findall(page):
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for node in data.get("@graph", [data]):
            node_type = node.get("@type")
            if node_type == "BusTrip" or (isinstance(node_type, list) and "BusTrip" in node_type):
                return node
    return {}


def parse_stops(trip):
    stops = []
    for entry in trip.get("itinerary", {}).get("itemListElement", []):
        stop = entry.get("item", entry)
        geo = stop.get("geo") or {}
        address = stop.get("address") or {}
        stops.append(
            {
                "name": stop.get("name"),
                "parish": address.get("addressLocality"),
                "lat": geo.get("latitude"),
                "lon": geo.get("longitude"),
            }
        )
    return stops


def parse_timetable(page):
    labels = [text(label) for label in TH.findall(page)]
    timetable = {key(label): [] for label in labels}
    body = re.search(r"<tbody>(.*?)</tbody>", page, re.S)
    if not body:
        return timetable
    for row in ROW.findall(body.group(1)):
        for index, cell in enumerate(CELL.findall(row)):
            if index < len(labels):
                timetable[key(labels[index])].extend(CLOCK.findall(cell))
    return timetable


def route_path(page):
    """The road the bus follows, as the map's own encoded polyline; None when it has no map."""
    match = MARKERS.search(page)
    if not match:
        return None
    try:
        markers = json.loads(html.unescape(match.group(1)))
    except ValueError:
        return None
    for marker in markers:
        if marker.get("type") == "route_path":
            return marker.get("geometry")
    return None


def parse_route(slug, page):
    trip = bus_trip(page)
    title = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
    pdf = re.search(r'href="(/routes/%s/timetable\.pdf)"' % re.escape(slug), page)
    duration = re.search(r"About (\d+) min end to end", page) or re.search(r"takes about (\d+) minutes", page)
    stations = trip.get("departureStop", {}), trip.get("arrivalStop", {})
    stops = parse_stops(trip)
    return {
        "slug": slug,
        "url": "https://transit246.com/routes/" + slug,
        "title": text(title.group(1)) if title else None,
        "route_number": re.sub(r"^Route\s+", "", trip.get("busName", "")),
        "from": stations[0].get("name"),
        "to": stations[1].get("name"),
        "parishes": list(dict.fromkeys(stop["parish"] for stop in stops if stop["parish"])),
        "timetable": parse_timetable(page),
        "stops": stops,
        "path": route_path(page),
        "duration_minutes": int(duration.group(1)) if duration else None,
        "return_route_slug": return_route(page, slug),
        "timetable_pdf_url": "https://transit246.com" + pdf.group(1) if pdf else None,
    }


def return_route(page, slug):
    section = page.find("Return Route")
    if section == -1:
        return None
    for candidate in route_slugs(page[section:]):
        if candidate != slug:
            return candidate
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="only fetch the first N routes")
    parser.add_argument("--output", default=OUTPUT)
    args = parser.parse_args()

    slugs = collect_slugs()
    if args.limit:
        slugs = slugs[: args.limit]
    print("transit246: %d routes" % len(slugs), file=sys.stderr)

    routes = []
    for index, slug in enumerate(slugs, 1):
        routes.append(parse_route(slug, fetch("https://transit246.com/routes/" + slug)))
        if index % 20 == 0 or index == len(slugs):
            print("  %d/%d" % (index, len(slugs)), file=sys.stderr)

    write_json(
        args.output,
        {
            "source": "transit246.com",
            "source_url": INDEX,
            "scraped_at": timestamp(),
            "route_count": len(routes),
            "routes": routes,
        },
    )
    print("transit246: wrote %s" % args.output, file=sys.stderr)


if __name__ == "__main__":
    main()
