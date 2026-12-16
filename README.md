# bb-bus-routes

Scrapers for Barbados bus route and timetable data, written against two public
sources. Each script writes one JSON file and touches nothing else.

| Script | Source | Output |
| --- | --- | --- |
| `scrape_transportboard.py` | [transportboard.com/route-finder](https://www.transportboard.com/route-finder/) | `data/transportboard.json` |
| `scrape_transit246.py` | [transit246.com/routes](https://transit246.com/routes) | `data/transit246.json` |
| `scrape_transit246_stops.py` | [transit246.com/stops](https://transit246.com/stops) | `data/transit246-stops.json` |
| `canonical.py` | the three scraped files | sorts the lists the crawl order decided |
| `crossref.py` | both route files | `data/crossref.json` |
| `graph.py` | `data/routes.json` | `data/graph.json` |
| `journey.py` | `data/graph.json` | prints journeys |
| `merge.py` | both route files, stop file | `data/routes.json` |
| `snap_paths.py` | `data/routes.json`, OSRM | `path_snapped` on lines the source draws coarsely |

Python 3.9, standard library only. Both sites allow these paths in robots.txt;
the scrapers use a 0.3s delay between requests and a descriptive User-Agent.

```sh
python3 scrape_transportboard.py          # 172 routes, about 3 minutes
python3 scrape_transit246.py              # 255 routes, about 5 minutes
python3 scrape_transit246_stops.py        # 645 stops, about 13 minutes
python3 canonical.py                      # sort what the crawl order decides
python3 crossref.py                       # pair the sources, write the audit
python3 merge.py                          # write the merged dataset
python3 snap_paths.py                     # route coarse lines through their stops
python3 graph.py                          # stops, interchanges and components
python3 journey.py --from "Bath Beach" --to "Airport"
python3 scrape_transportboard.py --limit 5 --output /tmp/check.json
python3 -m unittest                       # parser, merge policy, graph and journey tests
```

## The site

`crates/` is the app, `web/` is the site, `flake.nix` packages both and
provides a NixOS module. The **Rust search is the planner**; `journey.py` stays
as the data pipeline's reference and `scripts/parity.py` diffs the two on the
same pairs (17 of 20 sampled pairs agree exactly, the rest have no service in
either).

| Piece | What it does |
| --- | --- |
| `crates/core` | loads the merged dataset, round-based search (RAPTOR style), JSON shapes |
| `crates/server` | `bbbr`: axum API, MapKit tokens, static site |
| `web` | SvelteKit with adapter-static: one map that never unloads, and a panel beside it with two surfaces, `Plan` and `Browse`. A search box returns stops, bus numbers and areas in one list; `/route/:id` and `/stop/:id` stay prerendered pages |
| `prototype/` | the throwaway design prototype the planner's language came from |

The site plans the whole day and never asks for a departure time: the search
runs on each day the timetable publishes and boards every route that reaches the
start, keeping the best plan for each set of route numbers. So the list is every
way to make the trip, fastest first, with no clock times, no wait before the
first bus, and a chip on any option that does not run every day.

Search semantics: earliest arrival, at most four rides, walking allowed only as
an access step, an egress step, or one hop between rides. Times stay fractional
while searching and round half-to-even on output, so a trip renders the same
minute here as in `journey.py`.

Either end of a trip is a stop, a point or an area: a stop by name or by tapping
its dot, a point by tapping the map or by "my location", an area by a place name
that MapKit resolves. `/api/plan` takes a stop id, `lat,lon` or
`area:lat,lon,metres` for `from` and `to`. A point is offered to the search as
every stop within 800 m of it (at most eight, or the nearest one when none is
that close); an area is a district of radius at most 1.2 km with no walk counted,
because arriving anywhere inside it is what was asked for. A route is offered to
the search at one stop per stretch of stops inside the area, since a stretch is
the same bus at successive moments: its last stop to board at, its first to get
off at. A route that leaves the district and comes back offers a stop on each
pass, so a direct bus is never lost to its terminus. That keeps the work
proportional to the number of routes rather than to the stops of the district.

A day-wide plan sends `anytime=1` and no clock time, and `at=<index>` names the
one option whose legs come back: the rest are list rows, since a road polyline
per option is what turns a 50 KB answer into a megabyte.

The map shows every stop as a dot, named when you hover it or zoom to street
level; while a trip is drawn, every other dot steps back. A tapped leg of a
journey zooms to its stretch of road and lists the stops between board and
alight. Every line follows the road the bus actually takes rather than cutting
across the fields between stops. The planner keeps its trip in the address bar
(`/?from=54&to=13.0745,-59.4925`), and a browsed area in
`?surface=browse&area=13.09610,-59.61220&name=Bridgetown`, so both can be linked.

### Build and run

```sh
cargo test -p bbbr-core
cargo run -p bbbr-core --bin dump -- data web/src/lib/data.json
(cd web && npm install && npm run build)
MAPKIT_TEAM_ID=... MAPKIT_KEY_ID=... MAPKIT_KEY=~/Downloads/AuthKey_XXX.p8 \
  cargo run -p bbbr-server -- --data data --web web/build
```

The Maps key is only read by the server, on each token request; it is never
written into the repository or the site build.

### Nix

```sh
nix build .#bbbr          # binary + data + prerendered site
nix build .#checks.aarch64-darwin.bbbr-core
```

```nix
services.bbbr = {
  enable = true;
  mapkit = {
    teamId = "P5U52CGYGW";
    keyId = "3AN87MYXV7";
    keyFile = config.sops.secrets.mapkit.path;
  };
  caddy = { enable = true; host = "bbbr.jeiang.dev"; };
};
```

The module runs `bbbr` as an unprivileged user behind Caddy (or nginx), passes
the Maps key through `LoadCredential`, and serves the prerendered pages and the
API from one process.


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
  "path": "yz|nApwyjJo@{@MUI[CU@WBKFQJUj@cAFKp@mAd@eAJc@DY@IBa@?YC_@Ie@Mc@S_@[",
  "return_route_slug": "bowmanston-to-fairchild-street",
  "timetable_pdf_url": "https://transit246.com/routes/fairchild-street-to-bowmanston/timetable.pdf"
}
```

`path` is the road the bus follows, as the page's own Google-encoded polyline at
precision 5, taken from the markers of the route map. All 255 routes publish one,
about 2.3 KB each, and a stop on the route sits a few metres from the line on
average, so the path is the road rather than a guess between stops.

Timetable keys come from the column headings, so a route with fewer columns
gets fewer keys. A departure after midnight stays as printed (`00:05`).
`duration_minutes` is the page's own end-to-end estimate ("About 55 min end to
end"), present for routes that have a timetable.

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

`data/routes.json` holds one record per route direction. The stop path and the
road between those stops both come from Transit246, which is the only source
with coordinates; `path` is null on the 14 records without a stop list. Both
schedules are kept verbatim and every day carries a verdict, so the merged file
never invents a departure:

`path_snapped` appears only where the published line is too coarse to follow the
road. Route 4 is the one such service: its line carries 134 m between points
where the rest of the network carries 26-35 m, so `snap_paths.py` asks OSRM for
the road through that route's own stop sequence and keeps the answer beside the
published line. The site draws the snapped line and says so on the route page;
the published line stays as the source gave it. OSRM is needed only when that
script runs, never when the site is built.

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

### Return legs

Every record says how the trip can be made back:

| `return_kind` | Meaning |
| --- | --- |
| `reverse` | another record runs the same roads the other way |
| `different_road` | another record returns from the same place by a different road |
| `through` | no return record, but a record of the same number continues from the destination |
| `none` | nothing published |

`return_partner` names the record, `return_overlap` is the share of stops the
two have in common (1.0 means the same road; route 28 scores 0.08), and
`through_partner` points at a continuation even where a return exists. Pairing
uses two signals, because either alone misses cases: endpoints that swap names,
and shared stops that appear in opposite order — the second catches terminals
published under different names, such as `Royal Police Training Centre` for
`Fairy Valley` on route 12F.

125 records return the same way, 38 by a different road, 3 continue elsewhere
and 16 have nothing. For those 16, `return_evidence` records what hints a bus
still comes back: `declared_loop` for 33, 34 and 59, whose two ends the site
names identically, and `reverse_under_another_number` for 27D, 27E and 8AB,
whose closest reversed path is another number with about half its stops in
common. Six — 13B, 22, 25A, 4 (the airport leg), 50 and 51 — have no evidence
at all, and five more publish no stop list to compare.


## Transfer graph

`graph.py` turns the merged routes into a graph. Stops are nodes; consecutive
stops on a route are ride edges, and stops within walking distance are walk
edges, so a change can happen across the street rather than only at the same
kerb. The 619 stops form a single component across 168 routes, with 545 stops
served by more than one route. The 14 Transport Board routes without a stop path
appear in `routes_without_stops` and cannot be part of a journey.

### Completing a path

Transit246's stop list sometimes stops short of the terminal the route is named
for. Each route end gets a verdict, and only one of them changes the path:

| Verdict | Meaning |
| --- | --- |
| `exact` | the path ends at the named terminal |
| `on_path` | the path runs past the terminal, which is a stop along the way |
| `cluster` | the terminal is the same place under another name, within walking distance |
| `appended` | the terminal is a stop that another record of the same route number calls at, so it is added |
| `unavailable` | no such stop exists in the data, or no record of this service calls there |

Appending requires corroboration: a stop is added only when another record with
the same route number also calls there, so an appearance under a different
service is never enough. 6 terminals were appended (the longest new segment is
3.3 km), 1 was matched by a neighbouring name, and 144 of 168 routes now reach
both their terminals.

24 terminals stay out of reach, because Transit246 has no stop for the place at
all: `Sam Lords Castle`, `Boscobelle`, `Bridgetown`, `Porters/Westmoreland`,
`Howells & Ivy`, `Deacon's Road`, `Martin's Bay`, `Jackson/Warrens/Shop Hill`,
`St. Andrew's Church` and `Baxter's Bridge`. They are reported, never invented,
so a journey to those places correctly finds nothing.


| Setting | Default | Meaning |
| --- | --- | --- |
| `--walk-metres` | 400 | stops this close can be reached on foot (about 5 minutes) |
| `--walk-kmh` | 4.8 | walking speed, used to turn metres into minutes |
| `--bus-kmh` | 20 | fallback speed for routes with no published duration |

Walkable stops also form **clusters**: 398 groups covering the 619 stops, each
built around a seed stop so that a junction is one place. All four `Six Roads`
stops share cluster 292.

Each route carries `offsets`, the number of minutes from its origin to every
stop, scaled so the final offset equals the route's published end-to-end
duration. That is what turns a timetable of terminal departures into the
estimated time the bus reaches a stop further along. 124 of 168 routes have a
duration from Transit246; the rest are estimated from distance at `--bus-kmh`.

## Journey planning

`journey.py` runs a round-based search: each round boards the next departure the
current arrivals allow, rides to any later stop on that route, then walks at
most one hop to a nearby stop.

```sh
python3 journey.py --from "Fairchild Street Terminal" --to "Oistins Terminal" --time 08:00
# Fairchild Street Terminal → Oistins Terminal, weekday, leaving 08:00
# arrive 08:26 (26 min, 1 ride)
#    12A  Fairchild Street Terminal → Oistins Terminal  26 min  (08:00 → 08:26)
```

| Flag | Default | Meaning |
| --- | --- | --- |
| `--time` | now | leaving time, `HH:MM` |
| `--day` | today | `weekday`, `saturday` or `sunday` |
| `--schedule` | `auto` | `transportboard`, `transit246`, or `auto` (Transport Board when it has times that day, Transit246 otherwise) |
| `--max-rides` | 3 | vehicles boarded |
| `--allow-inferred-reverse` | off | let a one-way record with evidence run back |

Options are ordered by arrival time, then by fewest rides. A departure is only
considered within four hours of the requested time, so a timetable that has
finished for the day reports no journey instead of a bus the next morning.
Times past the origin terminal are estimates, since only terminal departures are
published.

Three rules keep the results honest. A route that already reaches the
destination is never combined with a second route. Boarding a second record of
the same route number is not a change, since the two records are the same
service. And a walk is at most one hop, so the planner cannot wander.

By default a one-way record cannot be used to come back. With
`--allow-inferred-reverse` it can: the recorded path is reversed and the
return departs the far end after the route's own duration plus a five minute
turnaround, on the theory that a vehicle reaching its terminal has to come back.
Only records with `return_evidence` get this, and an inferred leg is marked
`"inferred": true` in the output. On the real network it mostly fills gaps
rather than improving plans, because detours through town are often faster:
route 33's Hincks Street to Baxters Road is 22 minutes without it and 12 with it.

Stop names are matched ignoring punctuation and apostrophes, exact names first
and then the shortest substring match, so `St. Lucy Church` finds
`St Lucy Church` and `Sam Lords Castle` finds `Sam Lord's Castle` where that
stop exists.
