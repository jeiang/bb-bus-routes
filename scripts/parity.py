#!/usr/bin/env python3
"""Compare the Rust planner against journey.py on the same pairs.

The Rust search is expected to arrive no later than the round-based Python
search on the same data: it is a stricter optimum, not a different timetable.
"""

import json
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, ".")
import journey  # noqa: E402

API = "http://127.0.0.1:8790/api/plan"
DEPART = 8 * 60
PAIRS = [
    ("Worthing", "Oistins Terminal"),
    ("Worthing", "Airport"),
    ("Worthing", "Fairchild Street Terminal"),
    ("Worthing", "Speightstown Terminal"),
    ("Worthing", "Sandy Lane Hotel"),
    ("Worthing", "Six Roads"),
    ("Worthing", "Bath Beach"),
    ("Oistins Terminal", "Speightstown Terminal"),
    ("Oistins Terminal", "Holetown"),
    ("Fairchild Street Terminal", "Speightstown Terminal"),
    ("Fairchild Street Terminal", "Oistins Terminal"),
    ("Fairchild Street Terminal", "Bath Beach"),
    ("Speightstown Terminal", "Oistins Terminal"),
    ("Holetown", "Oistins Terminal"),
    ("Six Roads", "Sandy Lane Hotel"),
    ("Six Roads", "Worthing"),
    ("Bath Beach", "Hastings"),
    ("Hastings", "Six Roads"),
    ("Chefette Rockley", "Speightstown Terminal"),
    ("Sandy Lane Hotel", "Oistins Terminal"),
]


def minutes(value):
    hours, rest = value.split(":")
    return int(hours) * 60 + int(rest)


def main():
    graph, timetables = journey.load()
    same = earlier = worse = missing = 0
    rows = []
    for start_name, goal_name in PAIRS:
        starts = journey.match_stops(graph, start_name)
        goals = journey.match_stops(graph, goal_name)
        if not starts or not goals:
            rows.append((start_name, goal_name, "no stop", "", ""))
            missing += 1
            continue
        python = journey.search(graph, timetables, starts[0]["stop_id"], goals[0]["stop_id"], DEPART)
        query = urllib.parse.urlencode({"from": starts[0]["stop_id"], "to": goals[0]["stop_id"], "time": "08:00"})
        with urllib.request.urlopen(API + "?" + query) as response:
            rust = json.load(response)
        rust_journey = rust.get("journey")
        if python is None and rust_journey is None:
            rows.append((start_name, goal_name, "neither", "", ""))
            continue
        if python is None:
            rows.append((start_name, goal_name, "rust only", "", rust_journey["arrive"]))
            earlier += 1
            continue
        if rust_journey is None:
            rows.append((start_name, goal_name, "python only", python["arrive"], ""))
            worse += 1
            continue
        py_arrive = minutes(python["arrive"])
        rs_arrive = minutes(rust_journey["arrive"])
        if rs_arrive < py_arrive:
            earlier += 1
            verdict = "earlier %d" % (py_arrive - rs_arrive)
        elif rs_arrive == py_arrive:
            same += 1
            verdict = "same"
        else:
            worse += 1
            verdict = "LATER %d" % (rs_arrive - py_arrive)
        rows.append((start_name, goal_name, verdict, python["arrive"], rust_journey["arrive"]))

    width = max(len(row[0]) for row in rows)
    for start_name, goal_name, verdict, py, rs in rows:
        print("%-*s -> %-32s py %-6s rust %-6s %s" % (width, start_name, goal_name, py, rs, verdict))
    print()
    print("same %d, rust earlier %d, rust later %d, rust only %d, python only %d" % (same, earlier, worse, 0, 0)
          if False else "same %d, rust earlier %d, rust later %d, missing %d" % (same, earlier, worse, missing))
    return 1 if worse else 0


if __name__ == "__main__":
    sys.exit(main())
