//! Round-based search over the timetable, RAPTOR style.
//!
//! Each round may board one more vehicle than the last, so the first round that
//! reaches a stop is the fewest-rides way there and the last round is the
//! earliest arrival. Walking is allowed only as an access step, an egress step
//! or a single hop between rides.
//!
//! Times are minutes after midnight and stay fractional while searching: the
//! offsets come from measured distances, so rounding them early shifts a
//! connection by a minute.

use std::collections::HashMap;

use crate::data::{Data, Day, RouteIndex, StopIndex};

pub const MAX_RIDES: usize = 4;
const MAX_STEPS: usize = 64;

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Step {
    Walk {
        from: StopIndex,
        to: StopIndex,
        minutes: u32,
        metres: u32,
    },
    Ride {
        route: RouteIndex,
        board: StopIndex,
        alight: StopIndex,
        depart: f64,
        arrive: f64,
    },
}

/// A stop within walking reach of where a journey starts or ends, and the walk to it.
/// A journey that starts or ends at the stop itself has a walk of zero.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Reach {
    pub stop: StopIndex,
    pub minutes: u32,
    pub metres: u32,
}

impl Reach {
    pub fn at(stop: StopIndex) -> Reach {
        Reach { stop, minutes: 0, metres: 0 }
    }
}

#[derive(Debug, Clone)]
pub struct Plan {
    pub from: StopIndex,
    pub to: StopIndex,
    pub depart: u32,
    /// At the destination, the walk from the last stop included.
    pub arrive: f64,
    pub rides: u32,
    pub access: Reach,
    pub egress: Reach,
    pub legs: Vec<Step>,
}

impl Plan {
    pub fn minutes(&self) -> u32 {
        (self.arrive - self.depart as f64).round_ties_even() as u32
    }
}

/// Every option worth showing between two stops, earliest arrival first.
pub fn search(data: &Data, from: StopIndex, to: StopIndex, depart: u32, day: Day, max_rides: usize) -> Vec<Plan> {
    search_between(data, &[Reach::at(from)], &[Reach::at(to)], depart, day, max_rides)
}

/// Every option worth showing between two places, earliest arrival first.
/// Each place is the set of stops in walking reach of it.
pub fn search_between(data: &Data, from: &[Reach], to: &[Reach], depart: u32, day: Day, max_rides: usize) -> Vec<Plan> {
    let n = data.stops.len();
    let mut tau: Vec<Vec<f64>> = vec![vec![f64::INFINITY; n]; max_rides + 1];
    let mut pred: Vec<Vec<Option<Step>>> = vec![vec![None; n]; max_rides + 1];

    for source in from {
        tau[0][source.stop] = tau[0][source.stop].min(depart as f64 + source.minutes as f64);
    }
    // The walk to a stop is the access step, so only a start at the stop itself may walk on to a neighbour.
    for source in from.iter().filter(|source| source.metres == 0) {
        for edge in &data.stops[source.stop].walk {
            let arrive = depart as f64 + edge.minutes as f64;
            if arrive < tau[0][edge.to] {
                tau[0][edge.to] = arrive;
                pred[0][edge.to] = Some(Step::Walk {
                    from: source.stop,
                    to: edge.to,
                    minutes: edge.minutes,
                    metres: edge.metres,
                });
            }
        }
    }

    let mut best = f64::INFINITY;
    let mut rounds: Vec<(usize, Reach, f64)> = Vec::new();
    for round in 1..=max_rides {
        advance(data, &mut tau, &mut pred, round, day);
        if let Some((target, arrive)) = reached(&tau, &pred, to, round) {
            if arrive < best {
                best = arrive;
                rounds.push((round, target, arrive));
            }
        }
    }

    let mut plans: Vec<Plan> = Vec::new();
    for (round, egress, arrive) in rounds {
        let (legs, origin) = rebuild(&pred, egress.stop, round);
        let rides = legs.iter().filter(|step| matches!(step, Step::Ride { .. })).count() as u32;
        let Some(access) = from.iter().find(|source| source.stop == origin) else {
            continue;
        };
        if rides == 0 {
            continue;
        }
        plans.push(Plan {
            from: origin,
            to: egress.stop,
            depart,
            arrive,
            rides,
            access: *access,
            egress,
            legs,
        });
    }
    plans.sort_by(|a, b| a.arrive.total_cmp(&b.arrive).then(a.rides.cmp(&b.rides)));
    plans.dedup_by(|a, b| (a.arrive - b.arrive).abs() < 1e-9);
    plans
}

/// One round: board one more vehicle than the round before allows, then take at most one walk.
fn advance(data: &Data, tau: &mut [Vec<f64>], pred: &mut [Vec<Option<Step>>], round: usize, day: Day) {
    {
        let (previous, current) = tau.split_at_mut(round);
        current[0].copy_from_slice(&previous[round - 1]);
    }
    let mut ride_improved: Vec<StopIndex> = Vec::new();

    for (route_index, route) in data.routes.iter().enumerate() {
        let departures = &route.departures[day.index()];
        if departures.is_empty() {
            continue;
        }
        let mut trip: Option<usize> = None;
        let mut board_at = 0usize;
        let mut board_depart = f64::INFINITY;

        for position in 0..route.stops.len() {
            let stop = route.stops[position];
            let offset = route.offsets[position];

            if let Some(current) = trip {
                let arrive = departures[current] as f64 + offset;
                if arrive < tau[round][stop] && arrive >= board_depart {
                    tau[round][stop] = arrive;
                    pred[round][stop] = Some(Step::Ride {
                        route: route_index,
                        board: route.stops[board_at],
                        alight: stop,
                        depart: board_depart,
                        arrive,
                    });
                    ride_improved.push(stop);
                }
            }

            let ready = tau[round - 1][stop];
            if !ready.is_finite() {
                continue;
            }
            let next = departures.partition_point(|departure| (*departure as f64 + offset) < ready);
            if next >= departures.len() {
                continue;
            }
            let departure = departures[next] as f64 + offset;
            let current = trip.map(|current| departures[current] as f64 + offset);
            if current.map_or(true, |current| departure < current) {
                trip = Some(next);
                board_at = position;
                board_depart = departure;
            }
        }
    }

    // One walk hop after a ride, never a second in a row.
    for stop in ride_improved {
        let ready = tau[round][stop];
        for edge in &data.stops[stop].walk {
            let arrive = ready + edge.minutes as f64;
            if arrive < tau[round][edge.to] {
                tau[round][edge.to] = arrive;
                pred[round][edge.to] = Some(Step::Walk {
                    from: stop,
                    to: edge.to,
                    minutes: edge.minutes,
                    metres: edge.metres,
                });
            }
        }
    }
}

/// The stop in reach that a round reaches soonest, with the walk to the destination counted.
fn reached(tau: &[Vec<f64>], pred: &[Vec<Option<Step>>], to: &[Reach], round: usize) -> Option<(Reach, f64)> {
    to.iter()
        // Only a stop a ride got to sooner: one reached on foot from the start is not a bus journey.
        .filter(|target| tau[round][target.stop] < tau[0][target.stop])
        // A walk between stops may not be followed by the walk to the destination.
        .filter(|target| target.metres == 0 || !matches!(last_step(pred, target.stop, round), Some(Step::Walk { .. })))
        .map(|target| (*target, tau[round][target.stop] + target.minutes as f64))
        .min_by(|a, b| a.1.total_cmp(&b.1))
}

/// The ways to get there that board one particular route at one particular stop first.
///
/// The first bus is taken as given; later rounds look for the best continuation
/// from any stop it reaches.
fn search_riding_first(data: &Data, board: Reach, first: RouteIndex, day: Day, to: &[Reach], max_rides: usize) -> Vec<Plan> {
    let route = &data.routes[first];
    let departures = &route.departures[day.index()];
    if departures.is_empty() || max_rides == 0 {
        return Vec::new();
    }
    let Some(position) = route.stops.iter().position(|stop| *stop == board.stop) else {
        return Vec::new();
    };
    if position + 1 >= route.stops.len() {
        return Vec::new();
    }

    let n = data.stops.len();
    let mut tau: Vec<Vec<f64>> = vec![vec![f64::INFINITY; n]; max_rides + 1];
    let mut pred: Vec<Vec<Option<Step>>> = vec![vec![None; n]; max_rides + 1];

    // Time zero is leaving the origin; the bus keeps its own clock, so the wait is real here and
    // is taken off the plan once the first ride is known.
    tau[0][board.stop] = board.minutes as f64;
    let board_depart = departures[0] as f64 + route.offsets[position];
    for at in position..route.stops.len() {
        let stop = route.stops[at];
        let arrive = board_depart + (route.offsets[at] - route.offsets[position]);
        if arrive < tau[1][stop] {
            tau[1][stop] = arrive;
            pred[1][stop] = Some(Step::Ride {
                route: first,
                board: route.stops[position],
                alight: stop,
                depart: board_depart,
                arrive,
            });
        }
    }

    let mut rounds: Vec<(usize, Reach, f64)> = Vec::new();
    if let Some((target, arrive)) = reached(&tau, &pred, to, 1) {
        rounds.push((1, target, arrive));
    }
    for round in 2..=max_rides {
        advance(data, &mut tau, &mut pred, round, day);
        if let Some((target, arrive)) = reached(&tau, &pred, to, round) {
            rounds.push((round, target, arrive));
        }
    }

    let mut plans: Vec<Plan> = Vec::new();
    for (round, egress, arrive) in rounds {
        let (legs, _) = rebuild(&pred, egress.stop, round);
        let rides = legs.iter().filter(|step| matches!(step, Step::Ride { .. })).count() as u32;
        if rides == 0 {
            continue;
        }
        let mut plan = Plan {
            from: board.stop,
            to: egress.stop,
            depart: 0,
            arrive,
            rides,
            access: board,
            egress,
            legs,
        };
        start_at_the_first_ride(&mut plan);
        plans.push(plan);
    }
    plans
}

/// Every distinct way to make the trip on this day, fastest first.
///
/// Each candidate boards one particular route first, at that route's earliest
/// departure from a stop within reach of the start. So the answer does not
/// depend on a clock, and the minutes are the trip itself: no wait before the
/// first ride is counted, because there is no departure to wait for.
pub fn search_anytime(data: &Data, from: &[Reach], to: &[Reach], day: Day, max_rides: usize) -> Vec<Plan> {
    let mut best: HashMap<Vec<String>, Plan> = HashMap::new();
    for source in from {
        // Like a timed search, a place may walk once to the stop it boards at.
        let mut boards = vec![*source];
        if source.metres == 0 {
            boards.extend(data.stops[source.stop].walk.iter().map(|edge| Reach {
                stop: edge.to,
                minutes: edge.minutes,
                metres: edge.metres,
            }));
        }
        for board in boards {
            for route_index in &data.stops[board.stop].routes {
                for plan in search_riding_first(data, board, *route_index, day, to, max_rides) {
                    // A ride that takes no time stays where it started: a duplicated stop, not a bus.
                    if plan.legs.iter().any(|step| matches!(step, Step::Ride { depart, arrive, .. } if arrive <= depart)) {
                        continue;
                    }
                    let key = numbers_key(data, &plan);
                    match best.entry(key) {
                        std::collections::hash_map::Entry::Occupied(mut slot) => {
                            if plan.minutes() < slot.get().minutes() {
                                slot.insert(plan);
                            }
                        }
                        std::collections::hash_map::Entry::Vacant(slot) => {
                            slot.insert(plan);
                        }
                    }
                }
            }
        }
    }
    let mut rows: Vec<(Vec<String>, Plan)> = best.into_iter().collect();
    rows.sort_by(|a, b| a.1.minutes().cmp(&b.1.minutes()).then(a.1.rides.cmp(&b.1.rides)).then(a.0.cmp(&b.0)));
    rows.into_iter().map(|(_, plan)| plan).collect()
}

/// A journey, and the days of the week it can be made on.
#[derive(Debug)]
pub struct Journey {
    pub plan: Plan,
    pub days: Vec<Day>,
}

/// Every distinct way to make the trip on any day a route runs, fastest first.
///
/// A timetable is published per day, so a service that runs only on Sunday must not
/// vanish when the visitor is planning on a Tuesday. Each way carries the days it
/// runs instead, and the fastest day's version of it is the one kept.
pub fn search_anywhere(data: &Data, from: &[Reach], to: &[Reach], max_rides: usize) -> Vec<Journey> {
    // A day is independent of the others, so the three searches run side by side: an
    // area start is many sources, and three times that is felt.
    let days = [Day::Weekday, Day::Saturday, Day::Sunday];
    let found: Vec<Vec<Plan>> = std::thread::scope(|scope| {
        let handles: Vec<_> = days
            .iter()
            .map(|day| scope.spawn(move || search_anytime(data, from, to, *day, max_rides)))
            .collect();
        handles.into_iter().map(|handle| handle.join().unwrap_or_default()).collect()
    });

    let mut best: HashMap<Vec<String>, (Plan, [bool; 3])> = HashMap::new();
    for (day, plans) in days.iter().zip(found) {
        for plan in plans {
            let key = numbers_key(data, &plan);
            match best.entry(key) {
                std::collections::hash_map::Entry::Occupied(mut slot) => {
                    let (kept, days) = slot.get_mut();
                    days[day.index()] = true;
                    if plan.minutes() < kept.minutes() {
                        *kept = plan;
                    }
                }
                std::collections::hash_map::Entry::Vacant(slot) => {
                    let mut days = [false; 3];
                    days[day.index()] = true;
                    slot.insert((plan, days));
                }
            }
        }
    }
    let mut rows: Vec<(Vec<String>, Plan, [bool; 3])> =
        best.into_iter().map(|(key, (plan, days))| (key, plan, days)).collect();
    rows.sort_by(|a, b| a.1.minutes().cmp(&b.1.minutes()).then(a.1.rides.cmp(&b.1.rides)).then(a.0.cmp(&b.0)));
    rows.into_iter()
        .map(|(_, plan, runs)| Journey {
            plan,
            days: [Day::Weekday, Day::Saturday, Day::Sunday]
                .into_iter()
                .zip(runs)
                .filter(|(_, runs)| *runs)
                .map(|(day, _)| day)
                .collect(),
        })
        .collect()
}

/// Move a day-wide plan's start to the moment that just catches its first ride.
///
/// The legs stay the same; only the wait before the first bus is removed, since
/// no chosen departure asked for it.
fn start_at_the_first_ride(plan: &mut Plan) {
    let mut before = plan.access.minutes as f64;
    let mut first_ride = None;
    for step in &plan.legs {
        match step {
            Step::Walk { minutes, .. } => before += *minutes as f64,
            Step::Ride { depart, .. } => {
                first_ride = Some(*depart);
                break;
            }
        }
    }
    let Some(first) = first_ride else { return };
    plan.depart = (first - before).max(0.0).floor() as u32;
}

/// The route numbers a plan boards, in order: the same numbers are one option to a rider.
fn numbers_key(data: &Data, plan: &Plan) -> Vec<String> {
    plan.legs
        .iter()
        .filter_map(|step| match step {
            Step::Ride { route, .. } => Some(data.routes[*route].number.clone()),
            Step::Walk { .. } => None,
        })
        .collect()
}

fn last_step(pred: &[Vec<Option<Step>>], stop: StopIndex, round: usize) -> Option<Step> {
    (0..=round).rev().find_map(|probe| pred[probe][stop])
}

/// The steps that reach `to` in `round`, and the stop they start from.
fn rebuild(pred: &[Vec<Option<Step>>], to: StopIndex, round: usize) -> (Vec<Step>, StopIndex) {
    let mut steps: Vec<Step> = Vec::new();
    let mut stop = to;
    let mut at = round;
    for _ in 0..MAX_STEPS {
        let mut probe = at;
        let found = loop {
            if let Some(step) = pred[probe][stop] {
                break Some((step, probe));
            }
            if probe == 0 {
                break None;
            }
            probe -= 1;
        };
        match found {
            None => break,
            Some((Step::Walk { from, to, minutes, metres }, of_round)) => {
                steps.push(Step::Walk { from, to, minutes, metres });
                stop = from;
                at = of_round;
            }
            Some((Step::Ride { route, board, alight, depart, arrive }, of_round)) => {
                steps.push(Step::Ride { route, board, alight, depart, arrive });
                stop = board;
                at = of_round.saturating_sub(1);
            }
        }
    }
    steps.reverse();
    (steps, stop)
}
