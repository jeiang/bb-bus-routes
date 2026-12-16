//! JSON shapes shared by the API, the prerender dump and the tests.

use serde_json::{json, Value};

use crate::data::{clock, Data, Day, Route, StopIndex};
use crate::geo;
use crate::raptor::{Plan, Reach, Step};

pub fn stop_ref(data: &Data, index: StopIndex) -> Value {
    let stop = &data.stops[index];
    json!({
        "id": stop.id,
        "name": stop.name,
        "parish": stop.parish,
        "lat": (stop.lat * 100000.0).round() / 100000.0,
        "lon": (stop.lon * 100000.0).round() / 100000.0,
        "routes": stop.routes.len(),
        "numbers": numbers(data, index),
    })
}

pub fn numbers(data: &Data, index: StopIndex) -> Vec<String> {
    let mut numbers: Vec<String> = data.stops[index]
        .routes
        .iter()
        .map(|route| data.routes[*route].number.clone())
        .collect();
    numbers.sort();
    numbers.dedup();
    numbers
}

/// The best headway across the days a journey can be made on, so a Saturday-only
/// service does not report the weekday gap it does not have.
fn headway_on(route: &Route, days: &[Day]) -> Option<u32> {
    days.iter().filter_map(|day| route.headway(*day)).min()
}

/// A plan as the site renders it. A day-wide plan carries no clock times, since
/// it describes a way to make the trip rather than one particular departure, and
/// it names the days it can be made on.
///
/// Every option carries the summary a list row needs; only the one the reader has
/// open carries its legs, because a road polyline per option is what turns a plan
/// into a megabyte of JSON.
pub fn plan_json(data: &Data, plan: &Plan, days: &[Day], anytime: bool, with_legs: bool) -> Value {
    let legs: Vec<Value> = plan
        .legs
        .iter()
        .map(|step| match step {
            Step::Walk { from, to, minutes, metres } => json!({
                "type": "walk",
                "from": data.stops[*from].name,
                "to": data.stops[*to].name,
                "from_id": data.stops[*from].id,
                "to_id": data.stops[*to].id,
                "minutes": minutes,
                "metres": metres,
                "path": [stop_ref(data, *from), stop_ref(data, *to)],
            }),
            Step::Ride { route, board, alight, depart, arrive } => {
                let route = &data.routes[*route];
                let mut leg = json!({
                    "type": "ride",
                    "route_id": route.id,
                    "route_number": route.number,
                    "from": data.stops[*board].name,
                    "to": data.stops[*alight].name,
                    "from_id": data.stops[*board].id,
                    "to_id": data.stops[*alight].id,
                    "headway": headway_on(route, days),
                    "path": points(&road_between(data, route, *board, *alight)),
                    "between": stops_between_ref(data, route, *board, *alight),
                });
                leg["minutes"] = json!((arrive - depart).round_ties_even() as u32);
                if !anytime {
                    leg["depart"] = json!(clock(depart.round_ties_even() as u32));
                    leg["arrive"] = json!(clock(arrive.round_ties_even() as u32));
                }
                leg
            }
        })
        .collect();

    let rides_in_order: Vec<&Route> = plan
        .legs
        .iter()
        .filter_map(|step| match step {
            Step::Ride { route, .. } => Some(&data.routes[*route]),
            Step::Walk { .. } => None,
        })
        .collect();
    let board = plan.legs.iter().find_map(|step| match step {
        Step::Ride { board, .. } => Some(data.stops[*board].name.clone()),
        Step::Walk { .. } => None,
    });
    let alight = plan.legs.iter().rev().find_map(|step| match step {
        Step::Ride { alight, .. } => Some(data.stops[*alight].name.clone()),
        Step::Walk { .. } => None,
    });
    let walked: u32 = plan.access.minutes
        + plan.egress.minutes
        + plan
            .legs
            .iter()
            .filter_map(|step| match step {
                Step::Walk { minutes, .. } => Some(*minutes),
                Step::Ride { .. } => None,
            })
            .sum::<u32>();

    let mut value = json!({
        "minutes": plan.minutes(),
        "rides": plan.rides,
        "numbers": rides_in_order.iter().map(|route| route.number.clone()).collect::<Vec<String>>(),
        "headway": rides_in_order.first().and_then(|route| headway_on(route, days)),
        "board": board,
        "alight": alight,
        "walk_minutes": walked,
        "access": reach_json(data, plan.access),
        "egress": reach_json(data, plan.egress),
        "days": days.iter().map(|day| day.key()).collect::<Vec<&str>>(),
    });
    if with_legs {
        value["legs"] = json!(legs);
    }
    if anytime {
        value["anytime"] = json!(true);
    } else {
        value["depart"] = json!(clock(plan.depart));
        value["arrive"] = json!(clock(plan.arrive.round_ties_even() as u32));
    }
    value
}

/// The road a ride follows, between two of the route's stops.
///
/// Transit246's path runs in the order the stops are called at, so the stretch
/// between them is the slice of the path nearest to each. A route without a
/// path falls back to a straight line through the stops it calls at.
fn road_between(data: &Data, route: &Route, board: StopIndex, alight: StopIndex) -> Vec<(f64, f64)> {
    if route.path.len() < 2 {
        return stops_between(data, route, board, alight);
    }
    let board_stop = &data.stops[board];
    let alight_stop = &data.stops[alight];
    let start = nearest_vertex(&route.path, board_stop.lat, board_stop.lon);
    let end = nearest_vertex(&route.path, alight_stop.lat, alight_stop.lon);
    if start == end {
        return stops_between(data, route, board, alight);
    }
    let (low, high, reversed) = if start < end { (start, end, false) } else { (end, start, true) };
    let mut points = route.path[low..=high].to_vec();
    if reversed {
        points.reverse();
    }
    points
}

fn nearest_vertex(points: &[(f64, f64)], lat: f64, lon: f64) -> usize {
    let mut best = 0;
    let mut best_metres = f64::INFINITY;
    for (index, (point_lat, point_lon)) in points.iter().enumerate() {
        let metres = geo::haversine(lat, lon, *point_lat, *point_lon);
        if metres < best_metres {
            best_metres = metres;
            best = index;
        }
    }
    best
}

/// The stops a ride passes, board and alight included, so a leg can be opened.
fn stops_between_ref(data: &Data, route: &Route, board: StopIndex, alight: StopIndex) -> Vec<Value> {
    let from = route.stops.iter().position(|stop| *stop == board).unwrap_or(0);
    let to = route.stops.iter().position(|stop| *stop == alight).unwrap_or(route.stops.len() - 1);
    if from > to {
        return Vec::new();
    }
    route.stops[from..=to]
        .iter()
        .map(|index| json!({ "id": data.stops[*index].id, "name": data.stops[*index].name }))
        .collect()
}

fn stops_between(data: &Data, route: &Route, board: StopIndex, alight: StopIndex) -> Vec<(f64, f64)> {
    let from = route.stops.iter().position(|stop| *stop == board).unwrap_or(0);
    let to = route.stops.iter().position(|stop| *stop == alight).unwrap_or(route.stops.len() - 1);
    route.stops[from..=to]
        .iter()
        .map(|stop| {
            let stop = &data.stops[*stop];
            (stop.lat, stop.lon)
        })
        .collect()
}

fn points(points: &[(f64, f64)]) -> Vec<Value> {
    points
        .iter()
        .map(|(lat, lon)| {
            json!({
                "lat": (lat * 100000.0).round() / 100000.0,
                "lon": (lon * 100000.0).round() / 100000.0,
            })
        })
        .collect()
}

/// The walk between a place and the stop used for it; null when the place is that stop.
fn reach_json(data: &Data, reach: Reach) -> Value {
    if reach.metres == 0 {
        return Value::Null;
    }
    json!({
        "stop": stop_ref(data, reach.stop),
        "minutes": reach.minutes,
        "metres": reach.metres,
    })
}

pub fn route_json(data: &Data, route_index: usize, day: Day) -> Value {
    let route = &data.routes[route_index];
    let stops: Vec<Value> = route
        .stops
        .iter()
        .enumerate()
        .map(|(position, stop)| {
            let mut value = stop_ref(data, *stop);
            value["offset"] = json!(route.offsets[position].round() as u32);
            value
        })
        .collect();
    json!({
        "id": route.id,
        "number": route.number,
        "from": route.from,
        "to": route.to,
        "duration": route.duration_minutes,
        "headway": route.headway(day),
        "covers_to": route.covers_to,
        "stops": stops,
        "path": points(&route.path),
        "path_derived": route.path_derived,
    })
}

/// A route direction as a search result needs it, without the road it follows.
pub fn route_ref(data: &Data, route_index: usize, day: Day) -> Value {
    let route = &data.routes[route_index];
    json!({
        "id": route.id,
        "number": route.number,
        "from": route.from,
        "to": route.to,
        "headway": route.headway(day),
        "duration": route.duration_minutes,
        "stops": route.stops.len(),
    })
}

/// Where you can get to from a stop without changing buses.
pub fn stop_options(data: &Data, stop_index: StopIndex, day: Day) -> Vec<Value> {
    let mut rows: Vec<Value> = Vec::new();
    for route_index in &data.stops[stop_index].routes {
        let route = &data.routes[*route_index];
        let Some(board) = route.stops.iter().position(|stop| *stop == stop_index) else {
            continue;
        };
        if board + 1 >= route.stops.len() {
            continue;
        }
        let end = *route.stops.last().unwrap();
        let minutes = (route.offsets.last().unwrap() - route.offsets[board]).round() as u32;
        rows.push(json!({
            "route_id": route.id,
            "number": route.number,
            "to": route.to,
            "end": stop_ref(data, end),
            "minutes": minutes,
            "headway": route.headway(day),
        }));
    }
    rows.sort_by_key(|row| (row["minutes"].as_u64().unwrap_or(0), row["number"].as_str().unwrap_or("").to_string()));
    rows.dedup_by(|a, b| a["number"] == b["number"] && a["end"]["id"] == b["end"]["id"]);
    rows
}
