//! Onitama core: rules, search and a game record with the repetition rule.
//!
//! The rules here must stay identical to `onitama/engine.py`. That is checked
//! by `tests/test_rust_oracle.py`, which replays random games through both and
//! compares every move list and every resulting position.

pub mod cards_data;
pub mod eval;
pub mod game;
pub mod pst;
pub mod rules;
pub mod search;
pub mod table;
pub mod tune;
