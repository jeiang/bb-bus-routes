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

#[derive(Debug, Clone)]
pub struct Plan {
    pub from: StopIndex,
    pub to: StopIndex,
    pub depart: u32,
    pub arrive: f64,
    pub rides: u32,
    pub legs: Vec<Step>,
}

impl Plan {
    pub fn minutes(&self) -> u32 {
        (self.arrive - self.depart as f64).round_ties_even() as u32
    }
}

/// Every option worth showing, earliest arrival first.
pub fn search(data: &Data, from: StopIndex, to: StopIndex, depart: u32, day: Day, max_rides: usize) -> Vec<Plan> {
    if from == to {
        return Vec::new();
    }
    let n = data.stops.len();
    let mut tau: Vec<Vec<f64>> = vec![vec![f64::INFINITY; n]; max_rides + 1];
    let mut pred: Vec<Vec<Option<Step>>> = vec![vec![None; n]; max_rides + 1];

    tau[0][from] = depart as f64;
    for edge in &data.stops[from].walk {
        let arrive = depart as f64 + edge.minutes as f64;
        if arrive < tau[0][edge.to] {
            tau[0][edge.to] = arrive;
            pred[0][edge.to] = Some(Step::Walk {
                from,
                to: edge.to,
                minutes: edge.minutes,
                metres: edge.metres,
            });
        }
    }

    let mut rounds: Vec<(usize, f64)> = Vec::new();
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

        if tau[round][to] < tau[round - 1][to] {
            rounds.push((round, tau[round][to]));
        }
    }

    let mut plans: Vec<Plan> = Vec::new();
    for (round, arrive) in rounds {
        let legs = rebuild(&pred, to, round);
        if legs.is_empty() {
            continue;
        }
        let rides = legs.iter().filter(|step| matches!(step, Step::Ride { .. })).count() as u32;
        plans.push(Plan { from, to, depart, arrive, rides, legs });
    }
    plans.sort_by(|a, b| a.arrive.total_cmp(&b.arrive).then(a.rides.cmp(&b.rides)));
    plans.dedup_by(|a, b| (a.arrive - b.arrive).abs() < 1e-9);
    plans
}

fn rebuild(pred: &[Vec<Option<Step>>], to: StopIndex, round: usize) -> Vec<Step> {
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
    steps
}
