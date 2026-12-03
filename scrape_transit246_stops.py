"""Scrape Transit246 stop pages into data/transit246-stops.json.

/stops paginates 24 stops at a time. Each page carries a BusStop JSON-LD block
with coordinates and terminal/major flags, a numeric stop id in its map markers,
and one card per route serving the stop.
"""

import argparse
import html
import json
import os
import re
import sys

from common import fetch, text, timestamp, write_json

INDEX = "https://transit246.com/stops"
STOP_LINK = re.compile(r'href="/stops/([a-z0-9-]+)"')
JSON_LD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
ROUTE_CARD = re.compile(r'href="/routes/([a-z0-9-]+)"(.*?)</a>', re.S)
ROUTE_NUMBER = re.compile(r'<span class="font-black[^"]*">\s*(.*?)\s*</span>', re.S)
ROUTE_NAME = re.compile(r"<h3[^>]*>\s*(.*?)\s*</h3>", re.S)
MARKERS = re.compile(r'data-markers="([^"]+)"')
OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "transit246-stops.json")
MAX_PAGES = 80


def collect_slugs():
    slugs, page_number = [], 1
    while page_number <= MAX_PAGES:
        page = fetch(INDEX if page_number == 1 else "%s?page=%d" % (INDEX, page_number))
        found = [s for s in STOP_LINK.findall(page) if s not in slugs]
        if not found:
            break
        slugs.extend(found)
        print("  listing page %d: %d new stops" % (page_number, len(found)), file=sys.stderr)
        page_number += 1
    return slugs


def bus_stop(page):
    for raw in JSON_LD.findall(page):
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for node in data.get("@graph", [data]):
            if node.get("@type") == "BusStop":
                return node
    return {}


def properties(node):
    found = {}
    for item in node.get("additionalProperty", []):
        if item.get("name"):
            found[item["name"]] = item.get("value")
    return found


def stop_id(page):
    match = MARKERS.search(page)
    if not match:
        return None
    try:
        markers = json.loads(html.unescape(match.group(1)))
    except ValueError:
        return None
    return markers[0].get("stop_id") if markers else None


def parse_stop(slug, page):
    node = bus_stop(page)
    flags = properties(node)
    geo = node.get("geo") or {}
    address = node.get("address") or {}
    routes = []
    for route_slug, card in ROUTE_CARD.findall(page):
        if any(route["slug"] == route_slug for route in routes):
            continue
        number = ROUTE_NUMBER.search(card)
        name = ROUTE_NAME.search(card)
        routes.append(
            {
                "slug": route_slug,
                "route_number": text(number.group(1)) if number else "",
                "name": text(name.group(1)) if name else "",
            }
        )
    return {
        "slug": slug,
        "stop_id": stop_id(page),
        "name": node.get("name"),
        "parish": address.get("addressLocality"),
        "lat": geo.get("latitude"),
        "lon": geo.get("longitude"),
        "terminal": flags.get("Terminal"),
        "major_stop": flags.get("Major Stop"),
        "routes_served": flags.get("Routes Served"),
        "routes": routes,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="only fetch the first N stops")
    parser.add_argument("--output", default=OUTPUT)
    args = parser.parse_args()

    slugs = collect_slugs()
    if args.limit:
        slugs = slugs[: args.limit]
    print("transit246 stops: %d stops" % len(slugs), file=sys.stderr)

    stops = []
    for index, slug in enumerate(slugs, 1):
        try:
            stops.append(parse_stop(slug, fetch("https://transit246.com/stops/" + slug)))
        except Exception as error:  # keep the crawl going; report at the end
            print("  failed %s: %s" % (slug, error), file=sys.stderr)
        if index % 50 == 0 or index == len(slugs):
            print("  %d/%d" % (index, len(slugs)), file=sys.stderr)

    write_json(
        args.output,
        {
            "source": "transit246.com",
            "source_url": INDEX,
            "scraped_at": timestamp(),
            "stop_count": len(stops),
            "stops": stops,
        },
    )
    print("transit246 stops: wrote %s" % args.output, file=sys.stderr)


if __name__ == "__main__":
    main()
