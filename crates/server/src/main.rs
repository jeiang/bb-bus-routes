//! bbbr: the site and its journey API.

use std::collections::{HashMap, HashSet};
use std::net::SocketAddr;
use std::path::PathBuf;
use std::sync::Arc;

use axum::extract::{Path, Query, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::routing::get;
use axum::{Json, Router};
use bbbr_core::data::{clock, parse_clock, Day};
use bbbr_core::json;
use bbbr_core::{search_anywhere, search_between, Data, Plan, Reach};
use serde_json::{json, Value};
use tower_http::services::{ServeDir, ServeFile};
use tower_http::trace::TraceLayer;

mod token;

struct App {
    data: Data,
    maps: token::MapsConfig,
}

type Shared = Arc<App>;

#[tokio::main]
async fn main() -> Result<(), Box<dyn std::error::Error>> {
    tracing_subscriber::fmt()
        .with_env_filter(tracing_subscriber::EnvFilter::from_default_env())
        .init();

    let mut bind: SocketAddr = "127.0.0.1:8787".parse()?;
    let mut data_dir = PathBuf::from("data");
    let mut web_dir = PathBuf::from("web/build");
    let mut maps = token::MapsConfig::from_env();

    let mut args = std::env::args().skip(1);
    while let Some(flag) = args.next() {
        match flag.as_str() {
            "--bind" => bind = args.next().ok_or("--bind needs an address")?.parse()?,
            "--data" => data_dir = PathBuf::from(args.next().ok_or("--data needs a directory")?),
            "--web" => web_dir = PathBuf::from(args.next().ok_or("--web needs a directory")?),
            "--team-id" => maps.team_id = args.next().ok_or("--team-id needs a value")?,
            "--key-id" => maps.key_id = args.next().ok_or("--key-id needs a value")?,
            "--key-path" => maps.key_path = PathBuf::from(args.next().ok_or("--key-path needs a file")?),
            "--origin" => maps.origin = Some(args.next().ok_or("--origin needs a value")?),
            other => return Err(format!("unknown flag {other}").into()),
        }
    }

    let data = Data::load(&data_dir)?;
    tracing::info!(stops = data.stops.len(), routes = data.routes.len(), "loaded the dataset");
    let app = Arc::new(App { data, maps });

    let index = web_dir.join("index.html");
    let api = Router::new()
        .route("/health", get(health))
        .route("/plan", get(plan))
        .route("/route/{id}", get(route))
        .route("/stop/{id}", get(stop))
        .route("/nearby", get(nearby))
        .route("/stops", get(stops))
        .route("/routes", get(routes_list))
        .route("/token", get(token))
        .with_state(app);

    let router = Router::new()
        .nest("/api", api)
        .fallback_service(ServeDir::new(&web_dir).fallback(ServeFile::new(index)))
        .layer(TraceLayer::new_for_http());

    tracing::info!(%bind, web = %web_dir.display(), "listening");
    let listener = tokio::net::TcpListener::bind(bind).await?;
    axum::serve(listener, router).await?;
    Ok(())
}

fn error(status: StatusCode, message: impl Into<String>) -> Response {
    (status, Json(json!({ "error": message.into() }))).into_response()
}

async fn health(State(app): State<Shared>) -> Json<Value> {
    Json(json!({
        "stops": app.data.stops.len(),
        "routes": app.data.routes.len(),
    }))
}

/// How far a journey may walk to its first stop or from its last one.
const REACH_METRES: u32 = 800;
const REACH_STOPS: usize = 8;
/// An area is a district, not a point: wide enough to hold a town, narrow enough to
/// stay walkable. Every stop inside it is offered to the search, not the nearest few.
const AREA_METRES: f64 = 1200.0;

/// `lat,lon,radius` in metres, with the radius clamped to something a district has.
fn parse_area(rest: &str) -> Option<(f64, f64, f64)> {
    let mut parts = rest.split(',');
    let lat: f64 = parts.next()?.trim().parse().ok()?;
    let lon: f64 = parts.next()?.trim().parse().ok()?;
    let radius: f64 = parts.next()?.trim().parse().ok()?;
    if parts.next().is_some() || !lat.is_finite() || !lon.is_finite() || !radius.is_finite() {
        return None;
    }
    Some((lat, lon, radius.clamp(200.0, AREA_METRES)))
}

/// The stops an area can be boarded at, or alighted at, one per stretch.
///
/// Every stop inside the radius belongs to the area, but a route's stops inside it
/// come in stretches, and each stretch is the same bus at successive moments. For a
/// stretch that has somewhere to go afterwards, the last stop of it is the one to
/// board at: the bus reaches the destination at the same time and the trip begins
/// later, so riding across the district is not counted as travel. For a stretch that
/// was entered from somewhere before it, the first stop is the one to get off at.
///
/// A stretch that runs to the end of the route can be alighted at but not boarded
/// from, and one that begins the route can be boarded but not alighted at. Routes
/// that leave a district and come back therefore offer a stop on each pass rather
/// than only the terminus. Either way the work stays proportional to the number of
/// routes rather than the number of stops in the district.
fn area_reach(data: &Data, lat: f64, lon: f64, radius: f64, boarding: bool) -> Vec<Reach> {
    let inside: HashSet<usize> = data
        .nearest(lat, lon, data.stops.len())
        .iter()
        .filter(|near| f64::from(near.metres) <= radius)
        .map(|near| near.index)
        .collect();
    let mut seen = HashSet::new();
    let mut reach = Vec::new();
    for route in &data.routes {
        let last = route.stops.len().saturating_sub(1);
        let mut index = 0;
        while index < route.stops.len() {
            if !inside.contains(&route.stops[index]) {
                index += 1;
                continue;
            }
            let start = index;
            while index < last && inside.contains(&route.stops[index + 1]) {
                index += 1;
            }
            let stop = if boarding {
                (index < last).then_some(route.stops[index])
            } else {
                (start > 0).then_some(route.stops[start])
            };
            if let Some(stop) = stop {
                if seen.insert(stop) {
                    reach.push(Reach { stop, minutes: 0, metres: 0 });
                }
            }
            index += 1;
        }
    }
    reach
}

/// A stop id is that stop; `lat,lon` is every stop in walking reach, or the nearest one
/// when none is; `area:lat,lon,metres` is the area's stops with no walk counted, one
/// per route — the last for a boarding point, the first for an alighting one.
fn resolve(app: &App, value: &str, boarding: bool) -> Result<Vec<Reach>, Response> {
    if let Some(rest) = value.strip_prefix("area:") {
        let Some((lat, lon, radius)) = parse_area(rest) else {
            return Err(error(StatusCode::BAD_REQUEST, "an area is area:lat,lon,metres"));
        };
        let reach = area_reach(&app.data, lat, lon, radius, boarding);
        if reach.is_empty() {
            return Err(error(StatusCode::NOT_FOUND, "no stop in that area"));
        }
        return Ok(reach);
    }
    if let Some((lat, lon)) = value.split_once(',') {
        let lat: f64 = lat.parse().map_err(|_| error(StatusCode::BAD_REQUEST, "bad latitude"))?;
        let lon: f64 = lon.parse().map_err(|_| error(StatusCode::BAD_REQUEST, "bad longitude"))?;
        let near = app.data.nearest(lat, lon, REACH_STOPS);
        let within = near.iter().take_while(|stop| stop.metres <= REACH_METRES).count().max(1);
        let reach: Vec<Reach> = near
            .iter()
            .take(within)
            .map(|stop| Reach { stop: stop.index, minutes: stop.minutes, metres: stop.metres })
            .collect();
        if reach.is_empty() {
            return Err(error(StatusCode::NOT_FOUND, "no stop near that point"));
        }
        return Ok(reach);
    }
    let id: u32 = value.parse().map_err(|_| error(StatusCode::BAD_REQUEST, "stop ids are numbers or lat,lon"))?;
    let index = app.data.stop(id).ok_or_else(|| error(StatusCode::NOT_FOUND, "unknown stop"))?;
    Ok(vec![Reach::at(index)])
}

async fn plan(State(app): State<Shared>, Query(params): Query<HashMap<String, String>>) -> Response {
    let from = match params.get("from").map(|value| resolve(&app, value, true)) {
        Some(Ok(value)) => value,
        Some(Err(response)) => return response,
        None => return error(StatusCode::BAD_REQUEST, "from is required"),
    };
    let to = match params.get("to").map(|value| resolve(&app, value, false)) {
        Some(Ok(value)) => value,
        Some(Err(response)) => return response,
        None => return error(StatusCode::BAD_REQUEST, "to is required"),
    };
    let day = params.get("day").and_then(|value| Day::parse(value)).unwrap_or(Day::Weekday);
    let departure = params
        .get("time")
        .and_then(|value| parse_clock(value))
        .unwrap_or(8 * 60);
    let max_rides = params
        .get("max_rides")
        .and_then(|value| value.parse::<usize>().ok())
        .unwrap_or(bbbr_core::raptor::MAX_RIDES);

    // A day-wide search covers every day a route runs; a timed one stays on the day asked for.
    let anytime = params.get("anytime").is_some_and(|value| value == "1" || value == "true");
    // The search is best-first, so the tail of a very long list is strictly worse
    // than what a reader will ever look at.
    const MOST_OPTIONS: usize = 40;
    let journeys: Vec<(Plan, Vec<Day>)> = if anytime {
        search_anywhere(&app.data, &from, &to, max_rides)
            .into_iter()
            .take(MOST_OPTIONS)
            .map(|journey| (journey.plan, journey.days))
            .collect()
    } else {
        search_between(&app.data, &from, &to, departure, day, max_rides)
            .into_iter()
            .map(|plan| (plan, vec![day]))
            .collect()
    };
    // Only the option the reader has open needs its legs; the rest are list rows.
    let at = params.get("at").and_then(|value| value.parse::<usize>().ok()).unwrap_or(0);
    let options: Vec<Value> = journeys
        .iter()
        .enumerate()
        .map(|(index, (plan, days))| json::plan_json(&app.data, plan, days, anytime, index == at))
        .collect();
    // Without a journey, the nearest stop still names where each end resolved to.
    let access = journeys.first().map_or(from[0], |(plan, _)| plan.access);
    let egress = journeys.first().map_or(to[0], |(plan, _)| plan.egress);
    Json(json!({
        "from": json::stop_ref(&app.data, access.stop),
        "to": json::stop_ref(&app.data, egress.stop),
        "from_walk_minutes": access.minutes,
        "to_walk_minutes": egress.minutes,
        "departure": clock(departure),
        "day": day.label(),
        "journey": options.first(),
        "options": options,
    }))
    .into_response()
}

async fn route(State(app): State<Shared>, Path(id): Path<String>) -> Response {
    match app.data.route_index(&id) {
        Some(index) => Json(json::route_json(&app.data, index, Day::Weekday)).into_response(),
        None => error(StatusCode::NOT_FOUND, "unknown route"),
    }
}

async fn stop(State(app): State<Shared>, Path(id): Path<u32>) -> Response {
    match app.data.stop(id) {
        Some(index) => Json(json!({
            "stop": json::stop_ref(&app.data, index),
            "options": json::stop_options(&app.data, index, Day::Weekday),
            "through": app.data.stops[index]
                .routes
                .iter()
                .map(|route| json::route_ref(&app.data, *route, Day::Weekday))
                .collect::<Vec<Value>>(),
        }))
        .into_response(),
        None => error(StatusCode::NOT_FOUND, "unknown stop"),
    }
}

async fn stops(State(app): State<Shared>) -> Json<Value> {
    let rows: Vec<Value> = (0..app.data.stops.len()).map(|index| json::stop_ref(&app.data, index)).collect();
    Json(json!({ "stops": rows }))
}

/// The route directions as a search needs them: a number, its two ends, how often it runs.
async fn routes_list(State(app): State<Shared>) -> Json<Value> {
    let rows: Vec<Value> = (0..app.data.routes.len())
        .map(|index| json::route_ref(&app.data, index, Day::Weekday))
        .collect();
    Json(json!({ "routes": rows }))
}

async fn nearby(State(app): State<Shared>, Query(params): Query<HashMap<String, String>>) -> Response {
    let Some(value) = params.get("at") else {
        return error(StatusCode::BAD_REQUEST, "at=lat,lon is required");
    };
    let Some((lat, lon)) = value.split_once(',') else {
        return error(StatusCode::BAD_REQUEST, "at=lat,lon is required");
    };
    let (Ok(lat), Ok(lon)) = (lat.parse::<f64>(), lon.parse::<f64>()) else {
        return error(StatusCode::BAD_REQUEST, "at=lat,lon is required");
    };
    let limit = params.get("limit").and_then(|value| value.parse().ok()).unwrap_or(5);
    let rows: Vec<Value> = app
        .data
        .nearest(lat, lon, limit)
        .iter()
        .map(|near| {
            let mut value = json::stop_ref(&app.data, near.index);
            value["metres"] = json!(near.metres);
            value["walk_minutes"] = json!(near.minutes);
            value
        })
        .collect();
    Json(json!({ "stops": rows })).into_response()
}

async fn token(State(app): State<Shared>, headers: HeaderMap) -> Response {
    let origin = headers
        .get("origin")
        .and_then(|value| value.to_str().ok())
        .map(|value| value.to_string())
        .or_else(|| app.maps.origin.clone());
    match token::mint(&app.maps, origin.as_deref()) {
        Ok(token) => Json(token).into_response(),
        Err(message) => error(StatusCode::INTERNAL_SERVER_ERROR, message),
    }
}

#[cfg(test)]
mod tests {
    use std::collections::HashSet;

    use super::{area_reach, parse_area};

    #[test]
    fn an_area_is_three_numbers_and_nothing_else() {
        assert_eq!(parse_area("13.09,-59.61,900"), Some((13.09, -59.61, 900.0)));
        assert_eq!(parse_area("13.09,-59.61"), None, "a radius is required");
        assert_eq!(parse_area("13.09,-59.61,900,1"), None, "a fourth field is refused");
        assert_eq!(parse_area("north,-59.61,900"), None, "a name is not a coordinate");
        assert_eq!(parse_area("NaN,-59.61,900"), None, "not a number is not a place");
    }

    #[test]
    fn an_area_radius_stays_inside_the_island() {
        assert_eq!(parse_area("13.09,-59.61,10").map(|(_, _, r)| r), Some(200.0), "too small to be an area");
        assert_eq!(parse_area("13.09,-59.61,90000").map(|(_, _, r)| r), Some(1200.0), "an area is a district");
    }

    /// Inside a district a route's stops come in stretches, each one the same bus at
    /// successive moments: boarded at the end of a stretch, left at the start of one.
    #[test]
    fn a_route_is_boarded_at_the_end_of_each_stretch_in_an_area() {
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../data");
        let data = bbbr_core::Data::load(&dir).expect("the merged dataset loads");
        let (lat, lon, radius) = (13.0961, -59.6122, 1200.0);

        let inside: HashSet<usize> = data
            .nearest(lat, lon, data.stops.len())
            .iter()
            .filter(|near| f64::from(near.metres) <= radius)
            .map(|near| near.index)
            .collect();
        let board: HashSet<usize> = area_reach(&data, lat, lon, radius, true).iter().map(|r| r.stop).collect();
        let alight: HashSet<usize> = area_reach(&data, lat, lon, radius, false).iter().map(|r| r.stop).collect();

        assert!(inside.len() > 1, "Bridgetown holds more than one stop");
        let mut split = 0;
        for route in &data.routes {
            let last = route.stops.len().saturating_sub(1);
            let mut index = 0;
            while index < route.stops.len() {
                if !inside.contains(&route.stops[index]) {
                    index += 1;
                    continue;
                }
                let start = index;
                while index < last && inside.contains(&route.stops[index + 1]) {
                    index += 1;
                }
                if start > 0 {
                    assert!(alight.contains(&route.stops[start]), "{} is left at {}", route.id, start);
                }
                if index < last {
                    assert!(board.contains(&route.stops[index]), "{} is boarded at {}", route.id, index);
                }
                if start > 0 && index < last {
                    split += 1;
                }
                index += 1;
            }
        }
        assert!(split > 1, "a route crosses the district rather than ending in it");

        // A route that leaves the district and comes back used to offer only its
        // terminus here, where boarding goes nowhere.
        let howells = data
            .routes
            .iter()
            .find(|route| route.from == "Fairchild Street Terminal" && route.to == "Howells & Ivy")
            .expect("route 20 runs to Howells & Ivy");
        let offered: Vec<usize> = board.iter().copied().filter(|stop| howells.stops.contains(stop)).collect();
        assert!(!offered.is_empty(), "the direct bus out of town is still offered");
        assert!(
            offered.iter().all(|stop| *stop != howells.stops[howells.stops.len() - 1]),
            "its terminus is not a boarding point"
        );
    }
}
