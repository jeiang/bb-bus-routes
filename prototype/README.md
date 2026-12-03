# UI prototype

Throwaway. Three structural directions for the three screens of
bbbr.jeiang.dev, switchable with `?variant=`. The point is to choose a
direction before the SvelteKit app exists.

    python3 -m http.server 8787 -d prototype
    # then open http://localhost:8787/

Arrow keys or the floating bar cycle variants; the bar also jumps between
screens. All state lives in the query string, so any view is linkable:
`?variant=b&screen=stop&s=0&day=saturday`.

| Variant | Direction | Primary affordance |
| --- | --- | --- |
| A | Map fills the screen, everything else in a bottom sheet | the map |
| B | Printed ledger: timetable columns and a departure board | the schedule |
| C | Line diagram: the route as a metro-style spine | the line |

Screens are shared across variants:

- **route** — one route drawn, its times for a chosen day, its stop sequence
  with minutes from the origin, and what happens when the published path stops
  short of the terminal it is named for.
- **stop** — the routes that call at a stop with their next departures, plus
  stops within walking distance.
- **plan** — a saved origin-destination journey, leg by leg, and the state shown
  when the destination has no stop in the data at all.

## Data

`data.js` is generated from the real dataset by `extract.py`:

    python3 prototype/extract.py

Three routes (1, 12A, 10), three stops (Fairchild Street Terminal, Six Roads,
Sandy Lane Hotel) and three journeys, including one destination with no stop
(Sam Lords Castle). The 08:00 weekday clock is frozen so screenshots and
reviews stay stable.

Not real: the basemap is the Natural Earth Barbados outline (35 points), not
MapKit; times are the departures published for that day, not live positions.
