//! Loading the merged dataset into something the planner can scan.

use serde::Deserialize;
use std::collections::HashMap;
use std::path::Path;

use crate::geo;

pub type StopIndex = usize;
pub type RouteIndex = usize;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Day {
    Weekday,
    Saturday,
    Sunday,
}

impl Day {
    pub fn parse(value: &str) -> Option<Day> {
        match value {
            "weekday" | "mon_fri" => Some(Day::Weekday),
            "saturday" => Some(Day::Saturday),
            "sunday" | "sunday_holidays" => Some(Day::Sunday),
            _ => None,
        }
    }

    pub fn index(self) -> usize {
        match self {
            Day::Weekday => 0,
            Day::Saturday => 1,
            Day::Sunday => 2,
        }
    }

    pub fn label(self) -> &'static str {
        match self {
            Day::Weekday => "Mon-Fri",
            Day::Saturday => "Saturday",
            Day::Sunday => "Sunday",
        }
    }

    /// The name `parse` accepts, so a day survives a round trip through JSON.
    pub fn key(self) -> &'static str {
        match self {
            Day::Weekday => "weekday",
            Day::Saturday => "saturday",
            Day::Sunday => "sunday",
        }
    }

    fn transport_board_key(self) -> &'static str {
        match self {
            Day::Weekday => "mon_fri",
            Day::Saturday => "saturday",
            Day::Sunday => "sunday",
        }
    }

    fn transit246_key(self) -> &'static str {
        match self {
            Day::Weekday => "weekday",
            Day::Saturday => "saturday",
            Day::Sunday => "sunday_holidays",
        }
    }
}

#[derive(Debug, Clone, Copy)]
pub struct WalkEdge {
    pub to: StopIndex,
    pub metres: u32,
    pub minutes: u32,
}

#[derive(Debug, Clone)]
pub struct Stop {
    pub id: u32,
    pub name: String,
    pub parish: String,
    pub lat: f64,
    pub lon: f64,
    pub cluster: u32,
    pub walk: Vec<WalkEdge>,
    pub routes: Vec<RouteIndex>,
}

#[derive(Debug, Clone)]
pub struct Route {
    pub id: String,
    pub number: String,
    pub from: String,
    pub to: String,
    pub stops: Vec<StopIndex>,
    /// The road the bus follows, in the order the stops are called at.
    pub path: Vec<(f64, f64)>,
    /// True when that road is derived from the stops rather than published, since the published line is coarse.
    pub path_derived: bool,
    /// Minutes from the route origin, kept fractional so a stop time rounds like the pipeline's.
    pub offsets: Vec<f64>,
    /// Departures from the route's origin, minutes after midnight, one list per day.
    /// A departure printed after midnight is shifted past 24:00 so a trip keeps its order.
    pub departures: [Vec<u32>; 3],
    pub duration_minutes: Option<u32>,
    pub covers_to: bool,
}

impl Route {
    pub fn headway(&self, day: Day) -> Option<u32> {
        let times = &self.departures[day.index()];
        if times.len() < 2 {
            return None;
        }
        let mut gaps: Vec<u32> = times.windows(2).map(|w| w[1] - w[0]).filter(|g| *g > 0).collect();
        if gaps.is_empty() {
            return None;
        }
        gaps.sort_unstable();
        Some(gaps[gaps.len() / 2])
    }
}

#[derive(Debug)]
pub struct Data {
    pub stops: Vec<Stop>,
    pub routes: Vec<Route>,
    index: HashMap<String, RouteIndex>,
}

#[derive(Deserialize)]
struct RawGraph {
    stops: Vec<RawStop>,
    routes: HashMap<String, RawGraphRoute>,
}

#[derive(Deserialize)]
struct RawStop {
    stop_id: u32,
    name: String,
    #[serde(default)]
    parish: Option<String>,
    lat: f64,
    lon: f64,
    #[serde(default)]
    walk: Vec<(u32, u32, u32)>,
    #[serde(default)]
    cluster_id: u32,
}

#[derive(Deserialize)]
struct RawGraphRoute {
    #[serde(default)]
    route_number: String,
    stops: Vec<u32>,
    offsets: Vec<f64>,
    #[serde(default)]
    duration_minutes: Option<f64>,
}

#[derive(Deserialize)]
struct RawRoutes {
    routes: Vec<RawRecord>,
}

#[derive(Deserialize)]
struct RawRecord {
    id: String,
    #[serde(default)]
    route_number: String,
    from: String,
    to: String,
    #[serde(default)]
    duration_minutes: Option<f64>,
    #[serde(default)]
    path: Option<String>,
    /// A road path derived from the stop sequence, drawn in place of a published line that is too coarse.
    #[serde(default)]
    path_snapped: Option<String>,
    #[serde(default)]
    path_covers: Option<PathCovers>,
    #[serde(default)]
    timetable: HashMap<String, HashMap<String, Vec<String>>>,
}

#[derive(Deserialize)]
struct PathCovers {
    #[serde(default)]
    to: bool,
}

pub fn parse_clock(value: &str) -> Option<u32> {
    let (hours, minutes) = value.split_once(':')?;
    Some(hours.parse::<u32>().ok()? * 60 + minutes.parse::<u32>().ok()?)
}

pub fn clock(minutes: u32) -> String {
    let minutes = (minutes + 24 * 60) % (24 * 60);
    format!("{:02}:{:02}", minutes / 60, minutes % 60)
}

impl Data {
    pub fn load(dir: &Path) -> Result<Data, String> {
        let graph_raw = std::fs::read_to_string(dir.join("graph.json")).map_err(|e| format!("graph.json: {e}"))?;
        let routes_raw = std::fs::read_to_string(dir.join("routes.json")).map_err(|e| format!("routes.json: {e}"))?;
        let graph: RawGraph = serde_json::from_str(&graph_raw).map_err(|e| format!("graph.json: {e}"))?;
        let records: RawRoutes = serde_json::from_str(&routes_raw).map_err(|e| format!("routes.json: {e}"))?;

        let mut stops: Vec<Stop> = Vec::with_capacity(graph.stops.len());
        let mut stop_index: HashMap<u32, StopIndex> = HashMap::new();
        for raw in &graph.stops {
            stop_index.insert(raw.stop_id, stops.len());
            stops.push(Stop {
                id: raw.stop_id,
                name: raw.name.clone(),
                parish: raw.parish.clone().unwrap_or_default(),
                lat: raw.lat,
                lon: raw.lon,
                cluster: raw.cluster_id,
                walk: Vec::new(),
                routes: Vec::new(),
            });
        }
        for raw in &graph.stops {
            let from = stop_index[&raw.stop_id];
            stops[from].walk = raw
                .walk
                .iter()
                .filter_map(|(to, metres, minutes)| {
                    stop_index.get(to).map(|to| WalkEdge {
                        to: *to,
                        metres: *metres,
                        minutes: *minutes,
                    })
                })
                .collect();
        }

        let mut records_by_id: HashMap<&str, &RawRecord> = records.routes.iter().map(|r| (r.id.as_str(), r)).collect();
        let mut ids: Vec<&String> = graph.routes.keys().collect();
        ids.sort();

        let mut routes = Vec::new();
        let mut index = HashMap::new();
        for id in ids {
            let raw = &graph.routes[id];
            if raw.stops.len() < 2 || raw.stops.len() != raw.offsets.len() {
                continue;
            }
            let Some(record) = records_by_id.remove(id.as_str()) else {
                continue;
            };
            let mut stops_of_route = Vec::with_capacity(raw.stops.len());
            let mut complete = true;
            for stop_id in &raw.stops {
                match stop_index.get(stop_id) {
                    Some(stop) => stops_of_route.push(*stop),
                    None => {
                        complete = false;
                        break;
                    }
                }
            }
            if !complete {
                continue;
            }
            let departures = [
                day_departures(record, Day::Weekday),
                day_departures(record, Day::Saturday),
                day_departures(record, Day::Sunday),
            ];
            let (path, path_derived) = drawn_path(&record);
            index.insert(id.clone(), routes.len());
            routes.push(Route {
                id: id.clone(),
                number: if record.route_number.is_empty() {
                    raw.route_number.clone()
                } else {
                    record.route_number.clone()
                },
                from: record.from.clone(),
                to: record.to.clone(),
                stops: stops_of_route,
                path,
                path_derived,
                offsets: raw.offsets.clone(),
                departures,
                duration_minutes: record.duration_minutes.or(raw.duration_minutes).map(|d| d.round() as u32),
                covers_to: record.path_covers.as_ref().map(|c| c.to).unwrap_or(true),
            });
        }

        for (route_index, route) in routes.iter().enumerate() {
            for stop in &route.stops {
                if !stops[*stop].routes.contains(&route_index) {
                    stops[*stop].routes.push(route_index);
                }
            }
        }

        Ok(Data { stops, routes, index })
    }

    pub fn route(&self, id: &str) -> Option<&Route> {
        self.index.get(id).map(|i| &self.routes[*i])
    }

    pub fn route_index(&self, id: &str) -> Option<RouteIndex> {
        self.index.get(id).copied()
    }

    pub fn stop(&self, id: u32) -> Option<StopIndex> {
        self.stops.iter().position(|s| s.id == id)
    }

    /// Stops within walking distance of a point, nearest first.
    pub fn nearest(&self, lat: f64, lon: f64, limit: usize) -> Vec<Nearby> {
        let mut rows: Vec<Nearby> = self
            .stops
            .iter()
            .enumerate()
            .map(|(index, stop)| {
                let metres = geo::haversine(lat, lon, stop.lat, stop.lon);
                Nearby {
                    index,
                    metres: metres.round() as u32,
                    minutes: geo::walk_minutes(metres),
                }
            })
            .collect();
        rows.sort_by_key(|row| row.metres);
        rows.truncate(limit);
        rows
    }
}

#[derive(Debug, Clone, Copy)]
pub struct Nearby {
    pub index: StopIndex,
    pub metres: u32,
    pub minutes: u32,
}

/// The road to draw, and whether it was derived: the snapped line when the published one is too coarse.
fn drawn_path(record: &RawRecord) -> (Vec<(f64, f64)>, bool) {
    let snapped = record.path_snapped.as_deref().map(geo::decode_polyline).unwrap_or_default();
    if snapped.len() >= 2 {
        return (snapped, true);
    }
    (record.path.as_deref().map(geo::decode_polyline).unwrap_or_default(), false)
}

/// Transport Board wins when it published times for that day, Transit246 otherwise.
fn day_departures(record: &RawRecord, day: Day) -> Vec<u32> {
    let board = record
        .timetable
        .get("transportboard")
        .and_then(|days| days.get(day.transport_board_key()))
        .filter(|times| !times.is_empty());
    let times = board.or_else(|| {
        record
            .timetable
            .get("transit246")
            .and_then(|days| days.get(day.transit246_key()))
    });
    let mut minutes: Vec<u32> = times
        .map(|times| {
            times
                .iter()
                .filter_map(|value| parse_clock(value))
                .map(|value| if value < 4 * 60 { value + 24 * 60 } else { value })
                .collect()
        })
        .unwrap_or_default();
    minutes.sort_unstable();
    minutes.dedup();
    minutes
}
