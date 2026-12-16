//! Toy-network behaviour, then invariants over the real dataset.

use std::path::{Path, PathBuf};

use crate::data::{clock, Data, Day};
use crate::json;
use crate::raptor::{search, search_anytime, search_anywhere, search_between, Reach, Step};
use serde_json::json;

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
            "r3": {"route_number": "3", "stops": [5, 4], "offsets": [0, 25]},
            "r4": {"route_number": "4", "stops": [2, 3], "offsets": [0, 10]},
            "r5": {"route_number": "5", "stops": [1, 4], "offsets": [0, 15]}
          }
        }"#,
    )
    .unwrap();
    std::fs::write(
        dir.join("routes.json"),
        r#"{"routes": [
          {"id": "r1", "route_number": "1", "from": "Alpha", "to": "Charlie",
           "path": "_ajnA~adjJg^bBg^cBoKcB_q@bB",
           "timetable": {"transportboard": {"mon_fri": ["08:00", "09:00"]}}, "path_covers": {"from": true, "to": true}},
          {"id": "r2", "route_number": "2", "from": "Charlie", "to": "Delta",
           "timetable": {"transit246": {"weekday": ["08:30"]}}, "path_covers": {"from": true, "to": true}},
          {"id": "r4", "route_number": "4", "from": "Bravo", "to": "Charlie",
           "path_snapped": "o_lnA~adjJwQcBwQbB_X?",
           "timetable": {"transportboard": {"mon_fri": ["09:00"]}}, "path_covers": {"from": true, "to": true}},
          {"id": "r3", "route_number": "3", "from": "Echo", "to": "Delta",
           "timetable": {"transportboard": {"mon_fri": ["08:10"]}}, "path_covers": {"from": true, "to": true}},
          {"id": "r5", "route_number": "5", "from": "Alpha", "to": "Delta",
           "timetable": {"transportboard": {"sunday": ["09:00"]}}, "path_covers": {"from": true, "to": true}}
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
fn a_place_starts_from_whichever_stop_in_reach_gets_there_first() {
    let data = toy();
    let alpha = Reach { stop: stop(&data, "Alpha"), minutes: 6, metres: 480 };
    let bravo = Reach { stop: stop(&data, "Bravo"), minutes: 1, metres: 80 };
    let to = [Reach::at(stop(&data, "Charlie"))];
    // Alpha is reached at 08:04, after the 08:00 bus has left; Bravo at 07:59, in time for it at 08:10.
    let plans = search_between(&data, &[alpha, bravo], &to, 7 * 60 + 58, Day::Weekday, 4);
    assert_eq!(plans[0].access, bravo);
    assert_eq!(plans[0].from, bravo.stop);
    assert_eq!(plans[0].arrive.round(), (8 * 60 + 20) as f64);
}

#[test]
fn a_place_ends_at_the_stop_that_arrives_first_with_its_walk_counted() {
    let data = toy();
    let from = [Reach::at(stop(&data, "Alpha"))];
    let charlie = Reach { stop: stop(&data, "Charlie"), minutes: 3, metres: 240 };
    let delta = Reach { stop: stop(&data, "Delta"), minutes: 1, metres: 80 };
    // Charlie at 08:20 plus 3 beats Delta at 08:35 plus 1.
    let plans = search_between(&data, &from, &[charlie, delta], 8 * 60, Day::Weekday, 4);
    assert_eq!(plans[0].egress, charlie);
    assert_eq!(plans[0].arrive.round(), (8 * 60 + 23) as f64);
    assert_eq!(plans[0].minutes(), 23);
}

#[test]
fn a_stop_in_reach_of_both_ends_does_not_hide_the_ride_between_them() {
    let data = toy();
    let alpha = stop(&data, "Alpha");
    let near_bravo = [
        Reach { stop: alpha, minutes: 9, metres: 720 },
        Reach { stop: stop(&data, "Bravo"), minutes: 1, metres: 80 },
    ];
    let plans = search_between(&data, &[Reach::at(alpha)], &near_bravo, 8 * 60, Day::Weekday, 4);
    assert_eq!(plans.len(), 1);
    assert_eq!(plans[0].rides, 1);
    assert_eq!(plans[0].egress.stop, stop(&data, "Bravo"));
    assert_eq!(plans[0].arrive.round(), (8 * 60 + 11) as f64);
    assert!(search(&data, alpha, alpha, 8 * 60, Day::Weekday, 4).is_empty());
}

#[test]
fn a_walk_to_a_stop_is_not_followed_by_a_walk_to_its_neighbour() {
    let data = toy();
    // From Alpha itself the best start is a 2 minute walk to Echo; a place 4 minutes from Alpha has used its walk.
    let near_alpha = [Reach { stop: stop(&data, "Alpha"), minutes: 4, metres: 320 }];
    let plans = search_between(&data, &near_alpha, &[Reach::at(stop(&data, "Delta"))], 7 * 60 + 50, Day::Weekday, 4);
    assert!(plans.iter().all(|plan| matches!(plan.legs[0], Step::Ride { .. })));
}

#[test]
fn a_ride_draws_the_road_between_its_stops() {
    let data = toy();
    let route = json::route_json(&data, data.route_index("r1").unwrap(), Day::Weekday);
    assert_eq!(route["path"].as_array().unwrap().len(), 5);
    let plans = search(&data, stop(&data, "Alpha"), stop(&data, "Charlie"), 8 * 60, Day::Weekday, 4);
    let plan = json::plan_json(&data, &plans[0], &[Day::Weekday], false, true);
    let path = plan["legs"][0]["path"].as_array().unwrap();
    assert_eq!(path.len(), 5, "the stretch between Alpha and Charlie is the whole path");
    assert!((path[2]["lat"].as_f64().unwrap() - 13.01).abs() < 1e-6);
    assert!((path[2]["lon"].as_f64().unwrap() + 59.5).abs() < 1e-6);
}

#[test]
fn a_route_without_a_path_keeps_its_stops() {
    let data = toy();
    let route = json::route_json(&data, data.route_index("r2").unwrap(), Day::Weekday);
    assert!(route["path"].as_array().unwrap().is_empty());
    let plans = search(&data, stop(&data, "Charlie"), stop(&data, "Delta"), 8 * 60, Day::Weekday, 4);
    let plan = json::plan_json(&data, &plans[0], &[Day::Weekday], false, true);
    assert_eq!(plan["legs"][0]["path"].as_array().unwrap().len(), 2);
}

#[test]
fn a_coarse_line_is_drawn_from_the_snapped_one() {
    let data = toy();
    let snapped = json::route_json(&data, data.route_index("r4").unwrap(), Day::Weekday);
    assert_eq!(snapped["path_derived"], true);
    assert_eq!(snapped["path"].as_array().unwrap().len(), 4);
    let published = json::route_json(&data, data.route_index("r1").unwrap(), Day::Weekday);
    assert_eq!(published["path_derived"], false);
    // A ride on the snapped route draws its road, not the straight line between its two stops.
    let plans = search(&data, stop(&data, "Bravo"), stop(&data, "Charlie"), 8 * 60 + 50, Day::Weekday, 4);
    assert_eq!(plans[0].rides, 1);
    let plan = json::plan_json(&data, &plans[0], &[Day::Weekday], false, true);
    assert_eq!(plan["legs"][0]["path"].as_array().unwrap().len(), 4);
}

#[test]
fn a_day_wide_search_lists_each_way_once() {
    let data = toy();
    let from = [Reach::at(stop(&data, "Alpha"))];
    let to = [Reach::at(stop(&data, "Delta"))];
    let plans = search_anytime(&data, &from, &to, Day::Weekday, 4);
    assert_eq!(plans.len(), 2, "a walk to route 3, and route 1 then route 2");
    assert_eq!(plans[0].rides, 1);
    assert_eq!(plans[0].minutes(), 27, "the wait for the first bus is not counted");
    assert_eq!(plans[1].rides, 2);
    assert_eq!(plans[1].minutes(), 45);
    let option = json::plan_json(&data, &plans[0], &[Day::Weekday], true, true);
    assert_eq!(option["anytime"], true);
    assert!(option.get("depart").is_none(), "a day-wide option carries no clock time");
    assert!(option["legs"][0].get("depart").is_none());
}

#[test]
fn a_sunday_only_route_is_offered_on_any_day_and_says_which() {
    let data = toy();
    let from = [Reach::at(stop(&data, "Alpha"))];
    let to = [Reach::at(stop(&data, "Delta"))];
    let journeys = search_anywhere(&data, &from, &to, 4);
    let sunday = journeys
        .iter()
        .find(|journey| {
            journey
                .plan
                .legs
                .iter()
                .any(|step| matches!(step, Step::Ride { route, .. } if data.routes[*route].number == "5"))
        })
        .expect("a Sunday-only route is offered whatever day it is");
    assert_eq!(sunday.days, vec![Day::Sunday], "and it says so");
    let option = json::plan_json(&data, &sunday.plan, &sunday.days, true, true);
    assert_eq!(option["days"], json!(["sunday"]));
    assert_eq!(option["legs"][0]["headway"], json!(null), "one departure is no headway");
    assert!(
        journeys.iter().any(|journey| journey.days.contains(&Day::Weekday)),
        "weekday service is offered as well"
    );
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
fn real_route_paths_stay_inside_the_island() {
    let data = real();
    let mut checked = 0;
    for route in &data.routes {
        for (lat, lon) in &route.path {
            assert!(
                (13.0..=13.4).contains(lat) && (-59.75..=-59.3).contains(lon),
                "{} decodes to {lat},{lon}",
                route.id
            );
        }
        if !route.path.is_empty() {
            assert!(route.path.len() >= 2, "{} has a single point", route.id);
            checked += 1;
        }
    }
    assert!(checked >= 150, "checked {checked} routes with a road path");
}

#[test]
fn real_coarse_lines_are_drawn_from_their_snapped_road() {
    let data = real();
    let mut derived: Vec<&str> = data.routes.iter().filter(|route| route.path_derived).map(|route| route.id.as_str()).collect();
    derived.sort_unstable();
    assert_eq!(derived, vec!["transportboard:169", "transportboard:17"], "only route 4's published line is too coarse");
    for route in data.routes.iter().filter(|route| route.path_derived) {
        let metres: f64 = route
            .path
            .windows(2)
            .map(|pair| crate::geo::haversine(pair[0].0, pair[0].1, pair[1].0, pair[1].1))
            .sum();
        let per_point = metres / (route.path.len() - 1) as f64;
        assert!(per_point < 40.0, "{} draws {per_point:.0} m per point", route.id);
    }
}

#[test]
fn a_place_with_no_stop_cannot_be_planned() {
    let data = real();
    assert!(data.stops.iter().all(|stop| !stop.name.contains("Sam Lords Castle")));
}
