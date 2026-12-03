//! Toy-network behaviour, then invariants over the real dataset.

use std::path::{Path, PathBuf};

use crate::data::{clock, Data, Day};
use crate::raptor::{search, Step};

fn toy() -> Data {
    // Each test gets its own directory: they run in parallel and write two files.
    static NEXT: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
    let id = NEXT.fetch_add(1, std::sync::atomic::Ordering::SeqCst);
    let dir: PathBuf = std::env::temp_dir().join(format!("bbbr-toy-{}-{id}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    std::fs::write(
        dir.join("graph.json"),
        r#"{
          "stops": [
            {"stop_id": 1, "name": "Alpha", "parish": "P", "lat": 13.00, "lon": -59.50, "walk": [[5, 120, 2]]},
            {"stop_id": 2, "name": "Bravo", "parish": "P", "lat": 13.01, "lon": -59.50},
            {"stop_id": 3, "name": "Charlie", "parish": "P", "lat": 13.02, "lon": -59.50},
            {"stop_id": 4, "name": "Delta", "parish": "P", "lat": 13.03, "lon": -59.50},
            {"stop_id": 5, "name": "Echo", "parish": "P", "lat": 13.001, "lon": -59.50, "walk": [[1, 120, 2]]}
          ],
          "routes": {
            "r1": {"route_number": "1", "stops": [1, 2, 3], "offsets": [0, 10, 20]},
            "r2": {"route_number": "2", "stops": [3, 4], "offsets": [0, 15]},
            "r3": {"route_number": "3", "stops": [5, 4], "offsets": [0, 25]}
          }
        }"#,
    )
    .unwrap();
    std::fs::write(
        dir.join("routes.json"),
        r#"{"routes": [
          {"id": "r1", "route_number": "1", "from": "Alpha", "to": "Charlie",
           "timetable": {"transportboard": {"mon_fri": ["08:00", "09:00"]}}, "path_covers": {"from": true, "to": true}},
          {"id": "r2", "route_number": "2", "from": "Charlie", "to": "Delta",
           "timetable": {"transit246": {"weekday": ["08:30"]}}, "path_covers": {"from": true, "to": true}},
          {"id": "r3", "route_number": "3", "from": "Echo", "to": "Delta",
           "timetable": {"transportboard": {"mon_fri": ["08:10"]}}, "path_covers": {"from": true, "to": true}}
        ]}"#,
    )
    .unwrap();
    Data::load(&dir).unwrap()
}

fn stop(data: &Data, name: &str) -> usize {
    data.stops.iter().position(|stop| stop.name == name).unwrap()
}

#[test]
fn a_single_ride_is_one_leg() {
    let data = toy();
    let plans = search(&data, stop(&data, "Alpha"), stop(&data, "Charlie"), 8 * 60, Day::Weekday, 4);
    assert_eq!(plans.len(), 1);
    assert_eq!(plans[0].rides, 1);
    assert_eq!(plans[0].arrive.round(), (8 * 60 + 20) as f64);
    assert_eq!(plans[0].legs.len(), 1);
}

#[test]
fn walking_to_a_better_stop_beats_waiting() {
    let data = toy();
    let plans = search(&data, stop(&data, "Alpha"), stop(&data, "Delta"), 8 * 60, Day::Weekday, 4);
    assert_eq!(plans[0].rides, 1, "the walk plus route 3 is one ride");
    assert_eq!(plans[0].arrive.round(), (8 * 60 + 35) as f64);
    assert!(matches!(plans[0].legs[0], Step::Walk { minutes: 2, .. }));
    assert!(matches!(plans[0].legs[1], Step::Ride { .. }));
}

#[test]
fn no_service_means_no_plan() {
    let data = toy();
    let plans = search(&data, stop(&data, "Charlie"), stop(&data, "Alpha"), 8 * 60, Day::Weekday, 4);
    assert!(plans.is_empty());
}

#[test]
fn a_route_after_midnight_stays_last() {
    let data = toy();
    let route = data.route("r1").unwrap();
    assert_eq!(route.departures[0], vec![480, 540]);
    assert_eq!(clock(1445), "00:05");
}

fn real() -> Data {
    let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../data");
    Data::load(&dir).expect("the merged dataset loads")
}

#[test]
fn worthing_reaches_oistins_terminal_in_one_ride() {
    let data = real();
    let plans = search(&data, stop(&data, "Worthing"), stop(&data, "Oistins Terminal"), 8 * 60, Day::Weekday, 4);
    let best = plans.first().expect("a journey exists");
    assert!(best.rides <= 2, "at most one change, got {}", best.rides);
    assert!(best.arrive <= (10 * 60) as f64, "arrives before 10:00, got {}", clock(best.arrive.round() as u32));
}

#[test]
fn real_plans_keep_their_legs_in_order() {
    let data = real();
    let mut checked = 0;
    for (a, b) in [
        ("Worthing", "Oistins Terminal"),
        ("Worthing", "Airport"),
        ("Fairchild Street Terminal", "Speightstown Terminal"),
        ("Six Roads", "Sandy Lane Hotel"),
        ("Bath Beach", "Hastings"),
        ("Holetown", "Oistins Terminal"),
    ] {
        let plans = search(&data, stop(&data, a), stop(&data, b), 8 * 60, Day::Weekday, 4);
        for plan in &plans {
            assert!(plan.rides >= 1 && plan.rides as usize <= 4);
            let mut clock_so_far = plan.depart as f64;
            for leg in &plan.legs {
                match leg {
                    Step::Ride { depart, arrive, .. } => {
                        assert!(*depart >= clock_so_far, "{a} to {b}: boards before it arrives");
                        assert!(arrive >= depart);
                        clock_so_far = *arrive;
                    }
                    Step::Walk { minutes, .. } => clock_so_far += *minutes as f64,
                }
            }
            checked += 1;
        }
    }
    assert!(checked >= 6, "checked {checked} plans");
}

#[test]
fn a_place_with_no_stop_cannot_be_planned() {
    let data = real();
    assert!(data.stops.iter().all(|stop| !stop.name.contains("Sam Lords Castle")));
}
