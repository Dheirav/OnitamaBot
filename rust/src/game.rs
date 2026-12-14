//! One game: the position history, the result and the threefold repetition draw.
//!
//! Threefold repetition is our house rule, not the rulebook's (see RULES.md).
//! A position is the whole `State`, so the same pawns with different cards is
//! a different position, and a pass counts as a move.

use crate::rules::{apply, gen_moves, Move, MoveList, State, RED};

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Outcome {
    Red,
    Blue,
    Draw,
}

impl Outcome {
    pub fn name(self) -> &'static str {
        match self {
            Outcome::Red => "red",
            Outcome::Blue => "blue",
            Outcome::Draw => "draw",
        }
    }
}

/// How many times a position may occur before the game is a draw.
pub const REPETITION_LIMIT: usize = 3;

/// Occurrences of `s` among `history`. Equal states have equal piece counts,
/// and captures only ever remove pieces, so the scan can stop at the first
/// older state with more pieces: nothing before it can match.
pub fn occurrences(history: &[State], s: &State) -> usize {
    let pieces = s.pieces();
    let mut n = 0;
    for h in history.iter().rev() {
        if h.pieces() != pieces {
            break;
        }
        if h == s {
            n += 1;
        }
    }
    n
}

pub struct Game {
    /// Every position reached, the start first and the current one last.
    pub states: Vec<State>,
    pub moves: Vec<Move>,
    pub outcome: Option<Outcome>,
}

impl Game {
    pub fn new(start: State) -> Game {
        Game { states: vec![start], moves: Vec::new(), outcome: None }
    }

    pub fn state(&self) -> &State {
        self.states.last().expect("a game always has a position")
    }

    pub fn over(&self) -> bool {
        self.outcome.is_some()
    }

    pub fn legal_moves(&self, out: &mut MoveList) {
        out.len = 0;
        if !self.over() {
            gen_moves(self.state(), out);
        }
    }

    pub fn play(&mut self, m: Move) -> Result<(), String> {
        if self.over() {
            return Err("the game is over".into());
        }
        let mut list = MoveList::new();
        gen_moves(self.state(), &mut list);
        if !list.as_slice().contains(&m) {
            return Err("illegal move".into());
        }
        let (next, winner) = apply(self.state(), m);
        self.moves.push(m);
        match winner {
            Some(w) => {
                self.states.push(next);
                self.outcome = Some(if w == RED { Outcome::Red } else { Outcome::Blue });
            }
            None => {
                // The new position counts once it is on the record, itself included.
                let seen = occurrences(&self.states, &next) + 1;
                self.states.push(next);
                if seen >= REPETITION_LIMIT {
                    self.outcome = Some(Outcome::Draw);
                }
            }
        }
        Ok(())
    }

    pub fn undo(&mut self) -> Result<Move, String> {
        let m = self.moves.pop().ok_or("nothing to undo")?;
        self.states.pop();
        self.outcome = None;
        Ok(m)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::rules::{card_id, parse_square, BLUE};

    fn id(n: &str) -> u8 {
        card_id(n).unwrap()
    }

    fn start() -> State {
        State::initial([id("Tiger"), id("Ox")], [id("Crane"), id("Monkey")], id("Dragon"), RED)
    }

    fn mv(card: &str, from: &str, to: &str) -> Move {
        Move { card: id(card), from: parse_square(from).unwrap(), to: parse_square(to).unwrap() }
    }

    #[test]
    fn illegal_and_finished_games_refuse_moves() {
        let mut g = Game::new(start());
        assert!(g.play(mv("Tiger", "a1", "a2")).is_err(), "Tiger cannot step one forward");
        assert!(g.play(mv("Crane", "a5", "a4")).is_err(), "not blue's turn and not red's card");
        assert_eq!(g.moves.len(), 0);
        g.play(mv("Ox", "a1", "a2")).unwrap();
        assert_eq!(g.state().turn, BLUE);
    }

    #[test]
    fn undo_restores_the_position() {
        let mut g = Game::new(start());
        let before = *g.state();
        g.play(mv("Tiger", "a1", "a3")).unwrap();
        assert_ne!(*g.state(), before);
        g.undo().unwrap();
        assert_eq!(*g.state(), before);
        assert!(g.undo().is_err());
    }

    /// Red and blue shuffle their right-hand Student out and back. After a full cycle the position,
    /// hands and spare all return, which is a repeat. Found the same way as the Python test does.
    #[test]
    fn a_position_that_returns_three_times_is_a_draw() {
        // Search for a cycle with a small breadth-first search, so the test does not depend on a hand-written line.
        use std::collections::{HashMap, VecDeque};
        let s0 = start();
        let runner = [parse_square("a1").unwrap(), parse_square("e5").unwrap()];
        let mut q = VecDeque::new();
        let mut parent: HashMap<(State, u8, u8), ((State, u8, u8), Move)> = HashMap::new();
        let mut seen = std::collections::HashSet::new();
        q.push_back((s0, runner[0], runner[1]));
        seen.insert((s0, runner[0], runner[1]));
        let mut cycle: Option<Vec<Move>> = None;
        'outer: while let Some(node) = q.pop_front() {
            let (s, rr, rb) = node;
            let mut list = MoveList::new();
            gen_moves(&s, &mut list);
            for &m in list.as_slice() {
                let me_runner = if s.turn == RED { rr } else { rb };
                if m.from != me_runner || (s.bb[0] | s.bb[1]) & (1 << m.to) != 0 {
                    continue;
                }
                let (n, _) = apply(&s, m);
                let nnode = if s.turn == RED { (n, m.to, rb) } else { (n, rr, m.to) };
                if n == s0 {
                    let mut path = vec![m];
                    let mut cur = node;
                    while let Some(&(p, pm)) = parent.get(&cur) {
                        path.push(pm);
                        cur = p;
                    }
                    path.reverse();
                    cycle = Some(path);
                    break 'outer;
                }
                if seen.insert(nnode) {
                    parent.insert(nnode, (node, m));
                    q.push_back(nnode);
                }
            }
        }
        let cycle = cycle.expect("a non-capturing cycle exists from the start");
        let mut g = Game::new(s0);
        for &m in &cycle {
            g.play(m).unwrap();
        }
        assert_eq!(*g.state(), s0, "back to the identical position");
        assert!(!g.over(), "second occurrence is not yet a draw");
        for (i, &m) in cycle.iter().enumerate() {
            assert!(!g.over(), "ended early at step {i}");
            g.play(m).unwrap();
        }
        assert_eq!(g.outcome, Some(Outcome::Draw));
        assert_eq!(g.moves.len(), 2 * cycle.len());
        g.undo().unwrap();
        assert!(!g.over(), "undo reopens a drawn game");
    }
}
