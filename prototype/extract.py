import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner as P  # noqa: E402

ROUTE_IDS = ["transportboard:1", "transportboard:36", "transportboard:33"]
STOP_NAMES = ["Fairchild Street Terminal", "Six Roads", "Sandy Lane Hotel"]
HOME = {"lat": 13.0734, "lon": -59.5840, "label": "Worthing, Christ Church"}
DAY_KEYS = {"weekday": ("mon_fri", "weekday"), "saturday": ("saturday", "saturday"), "sunday": ("sunday", "sunday_holidays")}


def route_detail(route_id):
    route, record = P.ROUTES[route_id], P.timetables[route_id]
    seq = []
    for stop_id, offset in zip(route["stops"], route["offsets"]):
        seq.append({**P.stop_ref(stop_id), "offset": round(offset), "routes": len(P.STOPS[stop_id]["routes"])})
    days = {}
    for day, (tb_key, t246_key) in DAY_KEYS.items():
        days[day] = {
            "transportboard": record["timetable"].get("transportboard", {}).get(tb_key, []),
            "transit246": record["timetable"].get("transit246", {}).get(t246_key, []),
            "verdict": record["agreement"].get(tb_key),
        }
    return {
        "id": route_id,
        "number": record["route_number"] or "unlettered",
        "from": record["from"],
        "to": record["to"],
        "duration": record["duration_minutes"],
        "covers": record["path_covers"],
        "headway": P.headway(record),
        "sources": list(record["sources"].keys()),
        "days": days,
        "stops": seq,
    }


def stop_detail(name, at=480):
    stop = [s for s in P.graph["stops"] if P.journey.normalize(s["name"]) == P.journey.normalize(name)][0]
    rows = []
    for row in P.stop_routes(stop["stop_id"], limit=20):
        record = P.timetables[row["route_id"]]
        times = (record["timetable"].get("transportboard", {}).get("mon_fri")
                 or record["timetable"].get("transit246", {}).get("weekday") or [])
        offset = P.ROUTES[row["route_id"]]["offsets"][P.ROUTES[row["route_id"]]["stops"].index(stop["stop_id"])]
        upcoming = [t for t in times if P.journey.to_minutes(t) + offset >= at][:3]
        rows.append({"number": row["number"], "to": row["to"], "headway": row["headway"],
                     "next": [P.clock(P.journey.to_minutes(t) + offset) for t in upcoming]})
    return {
        "stop": {**P.stop_ref(stop["stop_id"]), "cluster": stop["cluster_id"], "parish": stop["parish"]},
        "routes": rows,
        "nearby": [{"name": P.STOPS[nid]["name"], "metres": metres, "minutes": minutes} for nid, metres, minutes in stop["walk"]],
    }


def home_payload():
    stops = P.nearest(HOME["lat"], HOME["lon"], limit=3)
    for stop in stops:
        stop["options"] = P.stop_routes(stop["id"], limit=8)
    return {"lat": HOME["lat"], "lon": HOME["lon"], "label": HOME["label"], "stops": stops}


def stops_all():
    return [
        {**P.stop_ref(stop["stop_id"]), "parish": stop["parish"], "cluster": stop["cluster_id"],
         "numbers": P.route_numbers(stop["stop_id"])}
        for stop in P.graph["stops"]
    ]


def missing_terminals():
    names = set()
    for detail in P.graph["terminals"]["details"]:
        if detail["reached"] or detail.get("reason") != "no such stop":
            continue
        record = P.timetables.get(detail["route_id"])
        if record:
            names.add(record[detail["terminal"]])
    return sorted(names)


out = {
    "coast": json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "coast.json")))["ring"],
    "home": home_payload(),
    "routes": [route_detail(route_id) for route_id in ROUTE_IDS],
    "stops": [stop_detail(name) for name in STOP_NAMES],
    "stopsAll": stops_all(),
    "unreachable": missing_terminals(),
    "network": {"stops": P.graph["stop_count"], "routes": P.graph["route_count"], "clusters": P.graph["cluster_count"]},
}
target = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.js")
with open(target, "w") as handle:
    handle.write("window.PROTO = " + json.dumps(out, ensure_ascii=False) + ";\n")
print("home", [(s["name"], s["metres"], len(s["options"])) for s in out["home"]["stops"]])
print("routes", [(r["number"], len(r["stops"]), r["duration"]) for r in out["routes"]])
print("stopsAll", len(out["stopsAll"]), "unreachable", len(out["unreachable"]), "bytes", os.path.getsize(target))
