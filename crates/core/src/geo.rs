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
    fn a_walk_never_rounds_down_to_zero() {
        assert_eq!(walk_minutes(10.0), 1);
        assert_eq!(walk_minutes(400.0), 5);
    }
}
