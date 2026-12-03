# UI prototype

Throwaway. One planning flow on the real Apple basemap, in the visual language
that won: start from where you are standing, then target any stop on the
island.

    MAPKIT_KEY=~/Downloads/AuthKey_XXXXXXXXXX.p8 python3 prototype/serve.py
    # then open http://localhost:8787/

## The flow

1. **You are here.** The sheet opens on the three nearest stops with walk
   minutes; the closest is your start. The map shows the 400 m walking ring.
2. **Target anywhere.** Type any stop name, or tap the map. A tap snaps to the
   nearest stop ("Wildey (1) · 6 min walk") and plans immediately.
3. **Change your start.** "Change" on the From slot lists the nearby stops
   again; picking one replans the same trip from there.
4. **The trip.** Door-to-door minutes (walking included), one row per leg with
   its own headway, a change marker when there is one, and "See the whole
   route" for any leg, which opens the full stop sequence.

Headways, not departure times: the timetable supports "every 30 min" and not
much more, so that is what the trip is built on. Exact departures stay one
level down, on the route sheet.

## Server

`serve.py` is the prototype's backend and needs only the standard library plus
the `openssl` binary:

| Route | Returns |
| --- | --- |
| `GET /` | static files from this directory |
| `GET /token` | a MapKit JS token, ES256-signed with `MAPKIT_KEY` |
| `GET /plan?fromId=&toId=&time=08:00` | a journey between two stops (or `from=lat,lon`) |
| `GET /route?id=` | one route: stops, offsets, headway |
| `GET /stop?id=` | what you can reach directly from a stop |

The Maps key never enters the repository: `serve.py` reads `MAPKIT_KEY` on each
mint and signs a 30 minute token bound to the requesting origin.

## Data

`data.js` is generated from the real dataset by `extract.py`
(`python3 prototype/extract.py`): three detailed routes, three detailed stops,
all 619 stops for nearest-stop maths, and the demo location.

Real: stop positions, route paths, walk links, timetables, headways, journey
search.

Not real, on purpose:

- **The clock.** Every plan leaves 08:00 on a weekday. There is no live bus
  position data, so a clock time would be a claim the data cannot support.
- **Your location.** A fixed demo point 285 m from Worthing, not geolocation.
- **The basemap** is Apple's, served by MapKit JS under your Maps ID. If the
  token fails, the page falls back to a flat coastline drawing.

`coast.json` is a Natural Earth outline used only by that fallback.
