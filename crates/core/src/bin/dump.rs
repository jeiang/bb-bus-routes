//! Writes the JSON the prerendered pages are built from.
//!
//!     cargo run -p bbbr-core --bin dump -- data web/src/lib/data.json

use std::path::Path;

use bbbr_core::data::Day;
use bbbr_core::{json, Data};
use serde_json::json;

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let data_dir = args.first().cloned().unwrap_or_else(|| "data".into());
    let out = args.get(1).cloned().unwrap_or_else(|| "web/src/lib/data.json".into());
    let data = Data::load(Path::new(&data_dir))?;

    let mut routes: Vec<serde_json::Value> = (0..data.routes.len())
        .map(|index| json::route_json(&data, index, Day::Weekday))
        .collect();
    routes.sort_by(|a, b| {
        let key = |value: &serde_json::Value| {
            let number = value["number"].as_str().unwrap_or("").to_string();
            let digits: String = number.chars().take_while(|c| c.is_ascii_digit()).collect();
            (digits.parse::<u32>().unwrap_or(u32::MAX), number, value["from"].as_str().unwrap_or("").to_string())
        };
        key(a).cmp(&key(b))
    });

    let stops: Vec<serde_json::Value> = data
        .stops
        .iter()
        .enumerate()
        .map(|(index, stop)| {
            json!({
                "id": stop.id,
                "name": stop.name,
                "parish": stop.parish,
                "lat": (stop.lat * 100000.0).round() / 100000.0,
                "lon": (stop.lon * 100000.0).round() / 100000.0,
                "numbers": json::numbers(&data, index),
                "options": json::stop_options(&data, index, Day::Weekday),
            })
        })
        .collect();

    let document = json!({ "routes": routes, "stops": stops });
    std::fs::write(&out, serde_json::to_string(&document)?)?;
    println!("{} routes, {} stops -> {out}", routes.len(), stops.len());
    Ok(())
}
