# bb-bus-routes

Scrapers for Barbados bus route and timetable data, written against two public
sources. Each script writes one JSON file and touches nothing else.

| Script | Source | Output |
| --- | --- | --- |
| `scrape_transportboard.py` | [transportboard.com/route-finder](https://www.transportboard.com/route-finder/) | `data/transportboard.json` |
| `scrape_transit246.py` | [transit246.com/routes](https://transit246.com/routes) | `data/transit246.json` |

Python 3.9, standard library only. Both sites allow these paths in robots.txt;
the scrapers use a 0.3s delay between requests and a descriptive User-Agent.

```sh
python3 scrape_transportboard.py          # 172 routes, about 3 minutes
python3 scrape_transit246.py              # 255 routes, about 5 minutes
python3 scrape_transportboard.py --limit 5 --output /tmp/check.json
python3 -m unittest                       # parser tests against saved fixtures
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

## Scope

Neither file is merged: the two sources name routes differently ("ABC Highway"
against "abc-highway") and no matching rule has been verified. The Transport
Board's School Buses and Tourist Attractions tabs are loaded by a separate
endpoint and are not scraped.
