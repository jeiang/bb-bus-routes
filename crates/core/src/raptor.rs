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

        let reached = to
            .iter()
            // Only a stop a ride got to sooner: one reached on foot from the start is not a bus journey.
            .filter(|target| tau[round][target.stop] < tau[0][target.stop])
            // A walk between stops may not be followed by the walk to the destination.
            .filter(|target| target.metres == 0 || !matches!(last_step(&pred, target.stop, round), Some(Step::Walk { .. })))
            .map(|target| (*target, tau[round][target.stop] + target.minutes as f64))
            .min_by(|a, b| a.1.total_cmp(&b.1));
        if let Some((target, arrive)) = reached {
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
