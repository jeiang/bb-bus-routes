import json, os, sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root)
import journey

graph, timetables = journey.load()
stops_by_id = {s["stop_id"]: s for s in graph["stops"]}
g_routes = graph["routes"]
records = timetables

ROUTE_IDS = ["transportboard:1", "transportboard:36", "transportboard:33"]
STOP_NAMES = ["Fairchild Street Terminal", "Six Roads", "Sandy Lane Hotel"]
PLANS = [("Six Roads", "Sandy Lane Hotel", 480), ("Fairchild Street Terminal", "Oistins Terminal", 480), ("Fairchild Street Terminal", "Sam Lords Castle", 480)]
DAY_KEYS = {"weekday": ("mon_fri", "weekday"), "saturday": ("saturday", "saturday"), "sunday": ("sunday", "sunday_holidays")}


def clock(total):
    return journey.to_clock(total)


def stop_ref(stop_id):
    s = stops_by_id[stop_id]
    return {"id": stop_id, "name": s["name"], "lat": round(s["lat"], 5), "lon": round(s["lon"], 5)}


def route_detail(rid):
    r, rec = g_routes[rid], records[rid]
    seq = [stop_ref(s) for s in r["stops"]]
    for st, off in zip(seq, r["offsets"]):
        st["offset"] = round(off)
        st["routes"] = len(stops_by_id[st["id"]]["routes"])
    days = {}
    for day, (tb_key, t246_key) in DAY_KEYS.items():
        days[day] = {
            "transportboard": rec["timetable"].get("transportboard", {}).get(tb_key, []),
            "transit246": rec["timetable"].get("transit246", {}).get(t246_key, []),
            "verdict": rec["agreement"].get(tb_key),
        }
    return {
        "id": rid, "number": rec["route_number"] or "unlettered",
        "from": rec["from"], "to": rec["to"],
        "duration": rec["duration_minutes"], "covers": rec["path_covers"],
        "return_kind": rec["return_kind"], "sources": list(rec["sources"].keys()),
        "days": days, "stops": seq,
    }


def find_stop(name):
    return [s for s in graph["stops"] if journey.normalize(s["name"]) == journey.normalize(name)][0]


def stop_detail(stop_id, at=480):
    s = stops_by_id[stop_id]
    rows = []
    for rid in s["routes"]:
        r, rec = g_routes.get(rid), records.get(rid)
        if not r or not rec or stop_id not in r["stops"]:
            continue
        offset = r["offsets"][r["stops"].index(stop_id)]
        times = rec["timetable"].get("transportboard", {}).get("mon_fri") or rec["timetable"].get("transit246", {}).get("weekday") or []
        upcoming = [t for t in times if journey.to_minutes(t) + offset >= at][:3]
        rows.append({
            "number": rec["route_number"] or "-", "to": rec["to"],
            "next": [clock(journey.to_minutes(t) + offset) for t in upcoming],
            "today_total": len(times),
        })
    rows.sort(key=lambda x: (x["next"][0] if x["next"] else "99:99", x["number"]))
    return {
        "stop": dict(stop_ref(stop_id), cluster=s["cluster_id"], parish=s["parish"]),
        "routes": rows[:14], "route_total": len(rows),
        "nearby": [{"name": stops_by_id[nid]["name"], "lat": round(stops_by_id[nid]["lat"], 5),
                    "lon": round(stops_by_id[nid]["lon"], 5), "metres": m, "minutes": t}
                   for nid, m, t in s["walk"]],
    }


def legs_of(result):
    legs = []
    for leg in result["legs"]:
        item = dict(leg)
        if leg["type"] == "ride":
            r = g_routes[leg["route_id"]]
            pair = None
            for i, sid in enumerate(r["stops"]):
                if stops_by_id[sid]["name"] != leg["from"]:
                    continue
                for j in range(i + 1, len(r["stops"])):
                    if stops_by_id[r["stops"][j]]["name"] == leg["to"] and round(r["offsets"][j] - r["offsets"][i]) == leg["minutes"]:
                        pair = (i, j)
                        break
                if pair:
                    break
            item["path"] = [stop_ref(sid) for sid in r["stops"][pair[0]:pair[1] + 1]] if pair else []
        else:
            item["path"] = [stop_ref(journey.match_stops(graph, leg["from"])[0]["stop_id"]),
                            stop_ref(journey.match_stops(graph, leg["to"])[0]["stop_id"])]
        legs.append(item)
    result["legs"] = legs
    return result


def missing_terminals():
    names = set()
    for d in graph["terminals"]["details"]:
        if d["reached"] or d.get("reason") != "no such stop":
            continue
        rec = records.get(d["route_id"])
        if rec:
            names.add(rec[d["terminal"]])
    return sorted(names)


def plan(start_name, goal_name, departure):
    start = journey.match_stops(graph, start_name)
    goal = journey.match_stops(graph, goal_name)
    base = {"query": [start_name, goal_name, clock(departure)], "start": stop_ref(start[0]["stop_id"]) if start else None}
    if not start or not goal:
        return {**base, "found": False, "reason": "no-stop", "unresolved": [n for n, hits in ((start_name, start), (goal_name, goal)) if not hits]}
    options, seen = [], set()
    for cap in (1, 2, 3):
        result = journey.search(graph, timetables, start[0]["stop_id"], goal[0]["stop_id"], departure, max_rides=cap)
        if result is None:
            continue
        key = (result["arrive"], result["rides"])
        if key in seen:
            continue
        seen.add(key)
        options.append(legs_of(result))
    if not options:
        return {**base, "found": False, "reason": "no-journey", "goal": stop_ref(goal[0]["stop_id"])}
    options.sort(key=lambda o: (o["arrive"], o["rides"]))
    return {**base, "found": True, "goal": stop_ref(goal[0]["stop_id"]), "options": options[:3]}


out = {
    "coast": json.load(open("prototype/coast.json"))["ring"],
    "routes": [route_detail(rid) for rid in ROUTE_IDS],
    "stops": [stop_detail(find_stop(n)["stop_id"]) for n in STOP_NAMES],
    "plans": [plan(a, b, t) for a, b, t in PLANS],
    "unreachable": missing_terminals(),
    "network": {"stops": graph["stop_count"], "routes": graph["route_count"], "clusters": graph["cluster_count"]},
}
os.makedirs("prototype", exist_ok=True)
with open("prototype/data.js", "w") as fh:
    fh.write("window.PROTO = " + json.dumps(out, ensure_ascii=False) + ";\n")
print("routes", [(r["number"], len(r["stops"]), r["duration"], r["covers"]) for r in out["routes"]])
print("stops", [(s["stop"]["name"], s["route_total"], len(s["nearby"])) for s in out["stops"]])
print("plans", [(p["query"][0], p["query"][1], p.get("found"), [(o["arrive"], o["rides"]) for o in p.get("options", [])], p.get("reason")) for p in out["plans"]])
print("unreachable", len(out["unreachable"]), out["unreachable"][:3])
print("bytes", os.path.getsize("prototype/data.js"))
