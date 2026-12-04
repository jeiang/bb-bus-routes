//! bbbr: the site and its journey API.

use std::collections::HashMap;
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
use bbbr_core::{search_anytime, search_between, Data, Reach};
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

/// Accepts a stop id or a lat,lon pair and returns the stop index plus its walk.
/// How far a journey may walk to its first stop or from its last one.
const REACH_METRES: u32 = 800;
const REACH_STOPS: usize = 8;

/// A stop id is that stop; `lat,lon` is every stop in walking reach, or the nearest one when none is.
fn resolve(app: &App, value: &str) -> Result<Vec<Reach>, Response> {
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
    let from = match params.get("from").map(|value| resolve(&app, value)) {
        Some(Ok(value)) => value,
        Some(Err(response)) => return response,
        None => return error(StatusCode::BAD_REQUEST, "from is required"),
    };
    let to = match params.get("to").map(|value| resolve(&app, value)) {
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

    let anytime = params.get("anytime").is_some_and(|value| value == "1" || value == "true");
    let plans = if anytime {
        search_anytime(&app.data, &from, &to, day, max_rides)
    } else {
        search_between(&app.data, &from, &to, departure, day, max_rides)
    };
    let options: Vec<Value> = plans.iter().map(|plan| json::plan_json(&app.data, plan, day, anytime)).collect();
    // Without a journey, the nearest stop still names where each end resolved to.
    let access = plans.first().map_or(from[0], |plan| plan.access);
    let egress = plans.first().map_or(to[0], |plan| plan.egress);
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
        }))
        .into_response(),
        None => error(StatusCode::NOT_FOUND, "unknown stop"),
    }
}

async fn stops(State(app): State<Shared>) -> Json<Value> {
    let rows: Vec<Value> = (0..app.data.stops.len()).map(|index| json::stop_ref(&app.data, index)).collect();
    Json(json!({ "stops": rows }))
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
