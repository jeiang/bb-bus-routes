# UI prototype

Throwaway. Three planning flows in one visual language, on the real Apple
basemap. The question this answers: how should someone standing somewhere in
Barbados get from "here" to a place, when the timetable only says roughly
when buses run.

    MAPKIT_KEY=~/Downloads/AuthKey_XXXXXXXXXX.p8 python3 prototype/serve.py
    # then open http://localhost:8787/

The floating bar at the bottom cycles variants with the arrow keys, or clicks
D, E and F directly.

| Variant | Flow | Primary affordance |
| --- | --- | --- |
| D | You are here → nearest stops → pick a destination → journey | the sheet |
| E | Two pins: tap the map to drop a destination, then plan | the map |
| F | What you can reach from here, straight through, no changes | the destination index |

All three keep clock times in a supporting role: the headline is the walk to
the stop, the ride, the change and how often the bus runs.

## Server

`serve.py` is the prototype's backend and needs only the standard library
plus the `openssl` binary:

| Route | Returns |
| --- | --- |
| `GET /` | static files from this directory |
| `GET /token` | a MapKit JS token, ES256-signed with `MAPKIT_KEY` |
| `GET /plan?fromId=&toId=&time=08:00` | a journey between two stops (or `from=lat,lon` for dropped pins) |
| `GET /route?id=` | one route: stops, offsets, headway |
| `GET /stop?id=` | what you can reach directly from a stop |

The Maps key never enters the repository: `serve.py` reads `MAPKIT_KEY` on
each mint and signs a 30 minute token bound to the requesting origin.

## Data

`data.js` is generated from the real dataset by `extract.py`
(`python3 prototype/extract.py`): the three detailed routes, three detailed
stops, all 619 stops for nearest-stop maths, and the demo location.

Real: stop positions, route paths, walk links, timetables, headways, journey
search.

Not real, on purpose:

- **The clock.** Every plan leaves 08:00 on a weekday. There is no live bus
  position data, so exact departures would be a claim the data cannot support;
  headways ("every 30 min") are what the timetable can support.
- **Your location.** A fixed demo point 285 m from Worthing, not geolocation.
- **The basemap** is Apple's, served by MapKit JS under your Maps ID. If the
  token fails, the page falls back to a flat coastline drawing.

`coast.json` is a Natural Earth outline used only by that fallback.
