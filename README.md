# bb-bus-routes

Scrapers for Barbados bus route and timetable data, written against two public
sources. Each script writes one JSON file and touches nothing else.

| Script | Source | Output |
| --- | --- | --- |
| `scrape_transportboard.py` | [transportboard.com/route-finder](https://www.transportboard.com/route-finder/) | `data/transportboard.json` |
| `scrape_transit246.py` | [transit246.com/routes](https://transit246.com/routes) | `data/transit246.json` |
| `scrape_transit246_stops.py` | [transit246.com/stops](https://transit246.com/stops) | `data/transit246-stops.json` |
| `crossref.py` | both route files | `data/crossref.json` |
| `graph.py` | `data/routes.json` | `data/graph.json` |
| `journey.py` | `data/graph.json` | prints journeys |
| `merge.py` | both route files, stop file | `data/routes.json` |

Python 3.9, standard library only. Both sites allow these paths in robots.txt;
the scrapers use a 0.3s delay between requests and a descriptive User-Agent.

```sh
python3 scrape_transportboard.py          # 172 routes, about 3 minutes
python3 scrape_transit246.py              # 255 routes, about 5 minutes
python3 scrape_transit246_stops.py        # 645 stops, about 13 minutes
python3 crossref.py                       # pair the sources, write the audit
python3 merge.py                          # write the merged dataset
python3 graph.py                          # stops, interchanges and components
python3 journey.py --from "Bath Beach" --to "Airport"
python3 scrape_transportboard.py --limit 5 --output /tmp/check.json
python3 -m unittest                       # parser, merge policy, graph and journey tests
```

## Transport Board

The route-finder page lists every route direction as a `data-busid` button.
Each timetable is a POST to `/wp-admin/admin-ajax.php` with
`action=bus_time_table&busid=<id>&isAjax=1`, which returns an HTML fragment.

```json
{
  "bus_id": 110,
  "route_number": "54",
  "name": "ABC Highway",
  "from": "Speightstown Terminal",
  "to": "Oistins",
  "timetable": {
    "mon_fri": ["06:00", "06:30"],
    "saturday": ["06:00", "07:00"],
    "sunday": ["07:00", "08:00"]
  },
  "description": "Bus departs the Speightstown Terminal to Station Hill, ...",
  "special_notes": ["There is no free transfer unto this service. ..."],
  "places_of_interest": ["Eddies Complex", "Sky Mall"],
  "live_map_url": "https://nimbus.wialon.com/locator/.../route/55008"
}
```

A route with no Sunday service has an empty `sunday` list. Schedules are
`HH:MM` in local time, exactly as the page prints them, and unsorted because
the site does not sort them.

## Transit246

The `/routes` listing paginates 30 routes to a page. Each route page carries a
three column timetable, a `BusTrip` JSON-LD block with every stop and its
coordinates, and links to the return route and a PDF timetable.

```json
{
  "slug": "fairchild-street-to-bowmanston",
  "url": "https://transit246.com/routes/fairchild-street-to-bowmanston",
  "title": "Fairchild Street to Bowmanston",
  "route_number": "7A",
  "from": "Fairchild Street Terminal",
  "to": "Massiah Street",
  "parishes": ["St. Michael", "St. George", "St. John"],
  "timetable": {
    "weekday": ["06:15", "07:15"],
    "saturday": ["06:15", "07:15"],
    "sunday_holidays": ["07:15", "08:15"]
  },
  "stops": [
    { "name": "Fairchild Street Terminal", "parish": "St. Michael", "lat": 13.0961, "lon": -59.6122 }
  ],
  "return_route_slug": "bowmanston-to-fairchild-street",
  "timetable_pdf_url": "https://transit246.com/routes/fairchild-street-to-bowmanston/timetable.pdf"
}
```

Timetable keys come from the column headings, so a route with fewer columns
gets fewer keys. A departure after midnight stays as printed (`00:05`).

## Cross-reference

`crossref.py` pairs the two sources so disagreements become visible instead of
being averaged away. Route numbers are the identity; within one number the
records are matched in stages, and each pair records which stage claimed it:

| Basis | Rule |
| --- | --- |
| `endpoints` | Transport Board's from and to are Transit246's first and last stop |
| `schedule` | weekday times overlap by at least 0.9 (Jaccard) |
| `partial endpoints` | only one of the two Transport Board endpoints matches a terminus |
| `weak schedule` | weekday overlap between 0.5 and 0.9 |

Times cannot be the only key: Transit246 names a route's arrival by its last stop
("Massiah Street") where Transport Board names the terminus ("Bowmanston"), so
identity is decided before schedules are compared. Current result: 158 of 172
Transport Board routes match a Transit246 record, and 123 of those have
identical timetables in both sources.

## Merged dataset

`data/routes.json` holds one record per route direction. The stop path comes
from Transit246, which is the only source with coordinates. Both schedules are
kept verbatim and every day carries a verdict, so the merged file never invents
a departure:

| Verdict | Meaning |
| --- | --- |
| `identical` | same departures in both sources |
| `transportboard_subset` | Transport Board lists fewer departures than Transit246 |
| `transit246_subset` | the reverse |
| `differs` | each source has departures the other lacks |
| `only_transportboard`, `only_transit246` | one source has no times that day |
| `no_times` | neither publishes a time |

Routes only one source has are kept: 14 Transport Board routes have no stop
path, and 10 Transit246 routes have no counterpart. Transit246's 87 `SCH`
school routes are left out to match the decision not to scrape Transport
Board's school services.

## Transfer graph

`graph.py` turns the merged routes into a graph: stops are nodes, and every
consecutive pair on a route is an edge. The 619 stops form a single component
across 168 routes, with 545 stops served by more than one route — those are the
places a change is possible. The 14 Transport Board routes without a stop path
appear in `routes_without_stops` and cannot be part of a journey.

`journey.py` searches that graph breadth-first, so a journey is a chain of legs
with a change at each shared stop. Options are ordered by changes, then by stops
travelled:

```sh
python3 journey.py --from "Six Roads" --to "Speightstown Terminal"
# 1. 2 changes, 28 stops
#    10     Six Roads          → Beulah              3 stops
#    55     Beulah             → Bussa Roundabout    9 stops
#    54C    Bussa Roundabout   → Speightstown        16 stops
```

Two rules keep the results honest. A route that already reaches the destination
is never combined with a second route, because riding on beats a manufactured
connection. And boarding a second record of the same route number is not counted
as a change, since the two records are the same service.

Stop names are matched ignoring punctuation, exact names first and substrings
otherwise, so `St. Lucy Church` finds `St Lucy Church`. Where a junction has
several stops (`Six Roads`, `Six Roads (1)`, `Six Roads (27)`), the exact name
wins; ask for the named stop you actually want.

Search covers up to three changes (`--max-transfers`) and ignores the clock
entirely: a journey is offered because the stops connect, not because a bus
leaves at a usable time. Combining it with the timetables in `data/routes.json`
is the next step.
