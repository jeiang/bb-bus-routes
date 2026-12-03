"""Scrape Transport Board routes and timetables into data/transportboard.json.

The route-finder page carries the route list; each timetable is served by the
site's admin-ajax.php endpoint, one POST per route.
"""

import argparse
import os
import re
import sys

from common import balanced_div, fetch, list_items, paragraphs, text, timestamp, write_json

BASE = "https://www.transportboard.com"
ROUTE_FINDER = BASE + "/route-finder/"
AJAX = BASE + "/wp-admin/admin-ajax.php"
OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "transportboard.json")

BUTTON = re.compile(r"<button data-busid='(\d+)'[^>]*>(.*?)</button>", re.S)
SPAN = "<span class='%s'>\\s*(.*?)\\s*</span>"
DIV = "<div class='%s'>\\s*(.*?)\\s*</div>"
SCHEDULE = re.compile(r'class="(MonToFri|Sat|Sun) schedule">\s*<h3>[^<]*</h3>(.*?)</div>', re.S)
CLOCK = re.compile(r"\d{1,2}:\d{2}")
DAY_KEYS = {"MonToFri": "mon_fri", "Sat": "saturday", "Sun": "sunday"}
LIVE_MAP = re.compile(r"(https://nimbus\.wialon\.com/locator/[^'\"\s]+)")


def span(block, name):
    match = re.search(SPAN % re.escape(name), block, re.S)
    return text(match.group(1)) if match else ""


def div(block, name):
    match = re.search(DIV % re.escape(name), block, re.S)
    return text(match.group(1)) if match else ""


def parse_route_list(page):
    routes = []
    for bus_id, block in BUTTON.findall(page):
        routes.append(
            {
                "bus_id": int(bus_id),
                "route_number": span(block, "route-number"),
                "name": span(block, "route-name"),
                "from": re.sub(r"^From\s+", "", span(block, "from")),
                "to": re.sub(r"^to\s+", "", span(block, "to")),
            }
        )
    return routes


def info_box(page, css_class):
    match = re.search(r"<div class='%s[^']*'>" % re.escape(css_class), page)
    return balanced_div(page, match.start()) if match else ""


def box_content(page, css_class):
    """Inner HTML of an info box's content div; some descriptions use divs, not paragraphs."""
    box = info_box(page, css_class)
    match = re.search(r"<div class='content'>", box)
    return balanced_div(box, match.start()) if match else box


def parse_timetable(page):
    timetable = {}
    for css_class, block in SCHEDULE.findall(page):
        timetable[DAY_KEYS[css_class]] = CLOCK.findall(block)
    return timetable


def parse_detail(page):
    notes = box_content(page, "bus-special-notes")
    live_map = LIVE_MAP.search(page)
    return {
        "timetable": parse_timetable(page),
        "description": text(box_content(page, "bus-route-description")),
        "special_notes": paragraphs(notes),
        "places_of_interest": list_items(notes),
        "live_map_url": live_map.group(1) if live_map else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, help="only fetch the first N routes")
    parser.add_argument("--output", default=OUTPUT)
    args = parser.parse_args()

    routes = parse_route_list(fetch(ROUTE_FINDER))
    if args.limit:
        routes = routes[: args.limit]
    print("transportboard: %d routes" % len(routes), file=sys.stderr)

    empty = []
    for index, route in enumerate(routes, 1):
        detail = fetch(AJAX, {"action": "bus_time_table", "busid": route["bus_id"], "isAjax": 1})
        route.update(parse_detail(detail))
        if not any(route["timetable"].values()):
            empty.append(route["bus_id"])
        if index % 20 == 0 or index == len(routes):
            print("  %d/%d" % (index, len(routes)), file=sys.stderr)

    write_json(
        args.output,
        {
            "source": "transportboard.com",
            "source_url": ROUTE_FINDER,
            "scraped_at": timestamp(),
            "route_count": len(routes),
            "routes": routes,
        },
    )
    print("transportboard: wrote %s" % args.output, file=sys.stderr)
    if empty:
        print("transportboard: no times published for bus ids %s" % empty, file=sys.stderr)


if __name__ == "__main__":
    main()
