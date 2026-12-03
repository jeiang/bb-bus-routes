//! Barbados bus route data, and a round-based journey search over it.

pub mod data;
pub mod geo;
pub mod json;
pub mod raptor;

pub use data::{clock, parse_clock, Data, Day, Nearby, Route, Stop, StopIndex};
pub use raptor::{search, Plan, Step};

#[cfg(test)]
mod tests;
