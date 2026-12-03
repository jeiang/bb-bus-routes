#!/usr/bin/env python3
"""Serve the prototype and mint MapKit JS tokens from a local Maps key.

    MAPKIT_KEY=~/Downloads/AuthKey_XXXXXXXXXX.p8 python3 prototype/serve.py

The key never enters the repository; it is read from MAPKIT_KEY on every mint.
Requires only the standard library and the openssl binary.
"""

import base64
import json
import os
import subprocess
import sys
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner  # noqa: E402

KEY_ID = os.environ.get("MAPKIT_KEY_ID", "3AN87MYXV7")
TEAM_ID = os.environ.get("MAPKIT_TEAM_ID", "P5U52CGYGW")
KEY_PATH = os.environ.get("MAPKIT_KEY", "")
TTL = 1800
ROOT = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", "8787"))


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def der_to_jose(der):
    """ECDSA DER signature -> the 64-byte r||s form JWS expects."""
    offset = 2
    if der[1] & 0x80:
        offset += der[1] & 0x7F
    values = []
    for _ in range(2):
        if der[offset] != 0x02:
            raise ValueError("unexpected DER tag")
        length = der[offset + 1]
        start = offset + 2
        raw = der[start:start + length].lstrip(b"\x00")
        values.append(raw.rjust(32, b"\x00"))
        offset = start + length
    return b"".join(values)


def mint(origin):
    if not KEY_PATH or not os.path.isfile(KEY_PATH):
        raise RuntimeError("MAPKIT_KEY is not set to a readable .p8 file")
    now = int(time.time())
    header = {"alg": "ES256", "kid": KEY_ID, "typ": "JWT"}
    payload = {"iss": TEAM_ID, "iat": now, "exp": now + TTL}
    if origin:
        payload["origin"] = origin
    signing_input = b64(json.dumps(header, separators=(",", ":")).encode()) + "." + b64(json.dumps(payload, separators=(",", ":")).encode())
    der = subprocess.run(
        ["openssl", "dgst", "-sha256", "-sign", os.path.expanduser(KEY_PATH)],
        input=signing_input.encode(), capture_output=True, check=True,
    ).stdout
    return signing_input + "." + b64(der_to_jose(der)), now + TTL


def parse_point(value):
    lat, lon = value.split(",")
    return float(lat), float(lon)


def plan_journey(query):
    """A journey between two stops, or between two points on the map."""
    start_id = query.get("fromId", [None])[0]
    goal_id = query.get("toId", [None])[0]
    from_walk = to_walk = 0
    if start_id:
        start_id = int(start_id)
    else:
        lat, lon = parse_point(query["from"][0])
        near = planner.nearest(lat, lon, limit=1, radius=2000)
        if not near:
            return {"error": "no stop near the start pin"}
        start_id, from_walk = near[0]["id"], near[0]["metres"]
    if goal_id:
        goal_id = int(goal_id)
    else:
        lat, lon = parse_point(query["to"][0])
        near = planner.nearest(lat, lon, limit=1, radius=2000)
        if not near:
            return {"error": "no stop near the destination pin"}
        goal_id, to_walk = near[0]["id"], near[0]["metres"]
    departure = query.get("time", ["08:00"])[0]
    minutes = planner.journey.to_minutes(departure)
    day = query.get("day", ["weekday"])[0]
    return {
        "from": {**planner.stop_ref(start_id), "walk_metres": from_walk},
        "to": {**planner.stop_ref(goal_id), "walk_metres": to_walk},
        "departure": departure,
        "day": day,
        "journey": planner.plan(start_id, goal_id, minutes, day),
    }


def route_detail(route_id):
    if route_id not in planner.ROUTES:
        return {"error": "unknown route"}
    record = planner.timetables[route_id]
    route = planner.ROUTES[route_id]
    times = (record["timetable"].get("transportboard", {}).get("mon_fri")
             or record["timetable"].get("transit246", {}).get("weekday") or [])
    return {
        "id": route_id,
        "number": record["route_number"] or "-",
        "from": record["from"],
        "to": record["to"],
        "duration": record["duration_minutes"],
        "headway": planner.headway(record),
        "covers": record["path_covers"],
        "first": times[0] if times else None,
        "last": times[-1] if times else None,
        "stops": [{**planner.stop_ref(stop_id), "offset": round(offset)}
                  for stop_id, offset in zip(route["stops"], route["offsets"])],
    }


def stop_options(stop_id):
    return {"options": planner.stop_routes(int(stop_id), limit=12)}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path.startswith("/plan"):
            return self.reply(plan_journey(parse_qs(url.query)))
        if url.path == "/route":
            return self.reply(route_detail(parse_qs(url.query).get("id", [""])[0]))
        if url.path == "/stop":
            return self.reply(stop_options(parse_qs(url.query).get("id", [""])[0]))
        if url.path != "/token":
            return super().do_GET()
        try:
            token, expires = mint(self.headers.get("Origin", ""))
        except Exception as error:  # noqa: BLE001 - reported to the page
            self.send_response(500)
            body = json.dumps({"error": str(error)}).encode()
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.reply({"token": token, "expires": expires}, cache=False)

    def reply(self, payload, cache=False):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store" if not cache else "public, max-age=60")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        if fmt.startswith('"GET /token'):
            return
        super().log_message(fmt, *args)


if __name__ == "__main__":
    print("prototype on http://localhost:%d/ (key: %s)" % (PORT, "set" if KEY_PATH else "MISSING"))
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
