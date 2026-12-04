//! JSON shapes shared by the API, the prerender dump and the tests.

use serde_json::{json, Value};

use crate::data::{clock, Data, Day, StopIndex};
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

pub fn plan_json(data: &Data, plan: &Plan, day: Day) -> Value {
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
                let path: Vec<Value> = route.stops[..]
                    .iter()
                    .enumerate()
                    .filter(|(position, _)| *position >= index_of(route.stops.as_slice(), *board) && *position <= index_of(route.stops.as_slice(), *alight))
                    .map(|(_, stop)| stop_ref(data, *stop))
                    .collect();
                json!({
                    "type": "ride",
                    "route_id": route.id,
                    "route_number": route.number,
                    "from": data.stops[*board].name,
                    "to": data.stops[*alight].name,
                    "from_id": data.stops[*board].id,
                    "to_id": data.stops[*alight].id,
                    "depart": clock(depart.round_ties_even() as u32),
                    "arrive": clock(arrive.round_ties_even() as u32),
                    "minutes": (arrive - depart).round_ties_even() as u32,
                    "headway": route.headway(day),
                    "path": path,
                })
            }
        })
        .collect();

    json!({
        "depart": clock(plan.depart),
        "arrive": clock(plan.arrive.round_ties_even() as u32),
        "minutes": plan.minutes(),
        "rides": plan.rides,
        "access": reach_json(data, plan.access),
        "egress": reach_json(data, plan.egress),
        "legs": legs,
    })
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

fn index_of(stops: &[StopIndex], stop: StopIndex) -> usize {
    stops.iter().position(|candidate| *candidate == stop).unwrap_or(0)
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
