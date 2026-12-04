//! Distance helpers shared by the planner and the API.

/// Mean Earth radius in metres.
const RADIUS: f64 = 6_371_000.0;

/// Walking speed used to turn metres into minutes, matching the data pipeline.
pub const WALK_KMH: f64 = 4.8;

pub fn haversine(lat1: f64, lon1: f64, lat2: f64, lon2: f64) -> f64 {
    let p1 = lat1.to_radians();
    let p2 = lat2.to_radians();
    let dp = p2 - p1;
    let dl = (lon2 - lon1).to_radians();
    let a = (dp / 2.0).sin().powi(2) + p1.cos() * p2.cos() * (dl / 2.0).sin().powi(2);
    2.0 * RADIUS * a.sqrt().asin()
}

/// Decodes a Google-encoded polyline at precision 5 into (lat, lon) pairs.
///
/// Transit246 publishes each route's road path this way; an unreadable tail ends
/// the path rather than inventing points.
pub fn decode_polyline(encoded: &str) -> Vec<(f64, f64)> {
    let bytes = encoded.as_bytes();
    let mut points = Vec::new();
    let mut position = 0;
    let (mut lat, mut lon): (i64, i64) = (0, 0);
    while position < bytes.len() {
        let Some(lat_delta) = next_delta(bytes, &mut position) else { break };
        let Some(lon_delta) = next_delta(bytes, &mut position) else { break };
        lat += lat_delta;
        lon += lon_delta;
        points.push((lat as f64 / 100_000.0, lon as f64 / 100_000.0));
    }
    points
}

fn next_delta(bytes: &[u8], position: &mut usize) -> Option<i64> {
    let mut value: i64 = 0;
    let mut shift = 0;
    loop {
        let byte = *bytes.get(*position)?;
        *position += 1;
        let chunk = byte as i64 - 63;
        if chunk < 0 {
            return None;
        }
        value = value.checked_add((chunk & 0x1f) << shift)?;
        if chunk < 0x20 {
            break;
        }
        shift += 5;
        if shift > 60 {
            return None;
        }
    }
    Some(if value & 1 == 1 { !(value >> 1) } else { value >> 1 })
}

pub fn walk_minutes(metres: f64) -> u32 {
    ((metres / 1000.0 / WALK_KMH) as f64 * 60.0).round().max(1.0) as u32
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn worthing_to_oistins_is_about_five_km() {
        let metres = haversine(13.0714, -59.5823, 13.0626, -59.5415);
        assert!((4_000.0..6_000.0).contains(&metres), "{metres}");
    }

    #[test]
    fn a_route_path_decodes_to_its_points() {
        let points = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@");
        assert_eq!(points.len(), 3);
        assert!((points[0].0 - 38.5).abs() < 1e-6 && (points[0].1 + 120.2).abs() < 1e-6);
        assert!((points[2].0 - 43.252).abs() < 1e-6 && (points[2].1 + 126.453).abs() < 1e-6);
    }

    #[test]
    fn an_unreadable_path_stops_where_it_stops_making_sense() {
        assert!(decode_polyline("").is_empty());
        assert!(decode_polyline("!!").is_empty());
    }

    #[test]
    fn a_walk_never_rounds_down_to_zero() {
        assert_eq!(walk_minutes(10.0), 1);
        assert_eq!(walk_minutes(400.0), 5);
    }
}
