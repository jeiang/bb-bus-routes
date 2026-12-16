//! Barbados bus route data, and a round-based journey search over it.

pub mod data;
pub mod geo;
pub mod json;
pub mod raptor;

pub use data::{clock, parse_clock, Data, Day, Nearby, Route, Stop, StopIndex};
pub use raptor::{search, search_anytime, search_anywhere, search_between, Journey, Plan, Reach, Step};

#[cfg(test)]
mod tests;
