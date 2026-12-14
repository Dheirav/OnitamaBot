//! Alpha-beta search.
//!
//! Work is limited by a count of positions, so the same position and the same budget always give the same move.
//! A clock can be given as a backstop, and when it is the clock that stops the search the answer depends on how
//! fast the machine is. A table of positions already searched is used when `Weights::tt` is on. With an endgame
//! table loaded, any position it covers is scored exactly instead of searched.
//!
//! That table of positions is normally made for one search and thrown away, which is what keeps a search a function
//! of its input. `search_kept` takes a table from the caller instead and hands it back, so the next search of the
//! same game starts from what this one worked out, and so does a search run on the opponent's time (`Limits::stop`
//! ends that one from another thread). A search with a kept table depends on the searches before it.
//!
//! Three things keep the tree small, and none of them changes the value a search to a given depth returns (without
//! the table of positions, which can): moves are tried in the order most likely to cut the search off (the table's
//! move, wins, captures, then quiet moves by `History`), every move after the first is first searched with an empty
//! window and only searched again if it turns out to be better, and the pass that the budget or the clock stops
//! part-way is still used when it has found a better move. docs/ENGINE-AUDIT.md has the measurements behind them.
//!
//! Scores are from the side to move. A win scores `WIN - plies`, so the
//! search prefers the quickest win and, when it is losing, the slowest loss.
//! A position repeated for the third time scores 0, like the game's draw.

use crate::game::{occurrences, REPETITION_LIMIT};
use crate::rules::{apply, gen_moves, tables, Move, MoveList, State, ARCH, MAX_MOVES};
use crate::eval::{evaluate, Weights};
use crate::table::{Table, Value};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::time::Instant;

pub const WIN: i32 = 30_000;
/// Any score beyond this is a proven forced win or loss within the search depth.
pub const MATE_BOUND: i32 = WIN - 1_000;
const INF: i32 = 32_000;
pub const MAX_DEPTH: u32 = 64;

#[derive(Clone, Copy, Debug)]
pub struct SearchResult {
    pub best: Option<Move>,
    /// From the side to move. Beyond `MATE_BOUND` it is a forced result.
    pub score: i32,
    /// The deepest iteration that finished.
    pub depth: u32,
    pub nodes: u64,
}

/// The evaluation with its default weights. See `eval::evaluate` for the features and how they are weighted.
pub fn eval(s: &State) -> i32 {
    evaluate(s, &Weights::DEFAULT)
}

/// How often a quiet move (not a capture, not a win) has cut a search off, by side, from-square and to-square,
/// weighted by the depth it happened at. A move that refuted one line usually refutes its neighbours too, so quiet
/// moves are tried in this order. It is cleared for every search, so a search depends only on its input.
type History = [[[u32; 25]; 25]; 2];

/// Wins first, then captures, then quiet moves by `history`. The sort is stable, so equal moves stay in the
/// generator's fixed order.
fn order(list: &mut MoveList, s: &State, history: &History) {
    let me = s.turn as usize;
    let opp = 1 - me;
    let mut keys = [0u32; MAX_MOVES];
    for i in 0..list.len {
        let m = list.moves[i];
        keys[i] = if m.is_pass() {
            0
        } else if m.to == s.master[opp] || (s.master[me] == m.from && m.to == ARCH[opp]) {
            u32::MAX
        } else if s.bb[opp] & (1 << m.to) != 0 {
            u32::MAX - 1
        } else {
            history[me][m.from as usize][m.to as usize].min(u32::MAX - 2)
        };
    }
    for i in 1..list.len {
        let (m, k) = (list.moves[i], keys[i]);
        let mut j = i;
        while j > 0 && keys[j - 1] < k {
            list.moves[j] = list.moves[j - 1];
            keys[j] = keys[j - 1];
            j -= 1;
        }
        list.moves[j] = m;
        keys[j] = k;
    }
}

/// A move read from the table of positions is tried before any move is generated, so it has to be checked first:
/// two positions can share a key, however rarely, and a move that is not legal here would corrupt the search. A
/// pass is left to the generator, which knows when it is forced.
fn playable(s: &State, m: Move) -> bool {
    if m.is_pass() {
        return false;
    }
    let me = s.turn as usize;
    s.hands[me].contains(&m.card)
        && s.bb[me] & (1 << m.from) != 0
        && tables().dest[m.card as usize][me][m.from as usize] & !s.bb[me] & (1 << m.to) != 0
}

/// Could `me` end the game with one move of the cards it holds: take the enemy Master, or step its own Master onto
/// the enemy arch? Read straight from the move tables, so it is cheap enough to run at the end of every line.
/// For the side that is not to move it says what that side threatens, because a move never changes the cards the
/// other side holds.
fn can_win(s: &State, me: usize) -> bool {
    let t = tables();
    let opp = 1 - me;
    // A Student of its own on the arch is in the Master's way: until 11 Dec 2026 this did not look, and called that
    // a win (docs/capture-search.md).
    let arch = (1u32 << ARCH[opp]) & !s.bb[me];
    let target = 1u32 << s.master[opp];
    for &card in &s.hands[me] {
        if t.dest[card as usize][me][s.master[me] as usize] & arch != 0 {
            return true;
        }
        let mut pieces = s.bb[me];
        while pieces != 0 {
            let sq = pieces.trailing_zeros() as usize;
            pieces &= pieces - 1;
            if t.dest[card as usize][me][sq] & target != 0 {
                return true;
            }
        }
    }
    false
}

// ---- the table of positions already searched ----

const EXACT: u8 = 0;
const LOWER: u8 = 1; // the true value is at least the stored one (the search was cut off)
const UPPER: u8 = 2; // the true value is at most the stored one

#[derive(Clone, Copy)]
struct Entry {
    key: u64,
    score: i32,
    depth: u8,
    bound: u8,
    mv: Option<Move>,
    /// The search that last wrote or used it (`Tt::age` then). Always 0 in a table made for one search.
    age: u8,
}

/// One table slot. `data` is an `Entry` packed into a word, and `check` is the position's key exclusive-ored with
/// that word. Threads read and write the two words without a lock, so a reader can see one writer's `check` beside
/// another's `data`. The key then comes out wrong and the slot reads as holding some other position, which costs a
/// little work and never gives a wrong answer.
struct Slot {
    check: AtomicU64,
    data: AtomicU64,
}

/// Set in every stored word, so that an empty slot (all zero) is never mistaken for an entry.
const OCCUPIED: u64 = 1 << 63;

fn pack(e: &Entry) -> u64 {
    let mv = match e.mv {
        Some(m) => 1 | (m.card as u64) << 1 | (m.from as u64) << 9 | (m.to as u64) << 17,
        None => 0,
    };
    // Scores lie within INF, which fits in 16 bits.
    OCCUPIED | (e.score as i16 as u16) as u64 | (e.depth as u64) << 16 | (e.bound as u64) << 24 | (e.age as u64) << 26 | mv << 34
}

fn unpack(key: u64, data: u64) -> Entry {
    let mv = data >> 34;
    Entry {
        key,
        score: data as u16 as i16 as i32,
        depth: (data >> 16) as u8,
        bound: (data >> 24) as u8 & 3,
        mv: (mv & 1 != 0).then(|| Move { card: (mv >> 1) as u8, from: (mv >> 9) as u8, to: (mv >> 17) as u8 }),
        age: (data >> 26) as u8,
    }
}

/// One slot per position hash, replaced when the new result searched at least as deep. The slot comes from the high
/// bits of the key. (It used to come from the low bits of a key whose lowest bit was always set, so half the table
/// could never be used.)
///
/// Made by `for_budget` it lives for one search call, and its size depends only on the budget, so the same input
/// always gives the same answer. Made by `kept` it is the caller's, and carries results from one search to the next.
/// Then a deep result about a position the game has left would hold its slot for ever, so every entry remembers
/// which search last wrote or used it, and one that the last two searches never touched gives way to anything.
pub struct Tt {
    slots: Vec<Slot>,
    mask: usize,
    /// Counts the searches this table has been through. It stays 0 in a table made for one search.
    age: u8,
}

impl Tt {
    fn for_budget(budget: u64) -> Tt {
        Tt::with_slots((budget / 2).clamp(1 << 12, 1 << 21).next_power_of_two() as usize)
    }
    /// A table to keep between searches, of 2^`log2_slots` slots of 16 bytes (22 is 64 MB).
    pub fn kept(log2_slots: u32) -> Tt {
        Tt::with_slots(1usize << log2_slots)
    }

    fn with_slots(entries: usize) -> Tt {
        let slots = (0..entries).map(|_| Slot { check: AtomicU64::new(0), data: AtomicU64::new(0) }).collect();
        Tt { slots, mask: entries - 1, age: 0 }
    }

    /// How many searches this table has been through: 0 for one that was just made.
    pub fn searches(&self) -> u32 {
        self.age as u32
    }
    fn slot(&self, key: u64) -> usize {
        (key >> 32) as usize & self.mask
    }
    /// A forced result that an earlier search worked out comes back with depth 0, which is never deep enough to be
    /// taken on trust, so it only says which move to try first and is proved again. It is true, but it can be many
    /// plies long. A search stops at the first pass that finds a forced win, and that win is the shortest only
    /// because a pass sees no further than its own depth: a long win taken from the table in the first pass would
    /// hide a shorter one, and from move to move the engine could wander between long wins and never get closer.
    fn get(&self, key: u64) -> Option<Entry> {
        let i = self.slot(key);
        let e = self.read(i).filter(|e| e.key == key)?;
        if e.age != self.age && e.score.abs() >= MATE_BOUND {
            return Some(Entry { depth: 0, ..e });
        }
        if e.age != self.age {
            self.write(i, Entry { age: self.age, ..e }); // still in use, so it is not stale
        }
        Some(Entry { age: self.age, ..e })
    }
    fn put(&self, key: u64, mut e: Entry) {
        let i = self.slot(key);
        e.age = self.age;
        // An entry of the search before this one keeps its slot against a shallower result, as one of this search
        // does. Letting it give way at once measured the same (docs/thinking-time.md), so the simpler reading stays.
        if self.read(i).map_or(true, |old| old.key == key || e.depth >= old.depth || self.age.wrapping_sub(old.age) >= 2) {
            self.write(i, e);
        }
    }
    /// A forced result found by a helper thread, kept only as the move to try first (depth 0 is never taken on
    /// trust). A helper runs ahead of the main thread, so its win may be a long one that the main thread's pass
    /// could not yet see, and the main thread stops at the first pass that finds a forced win: taking it over would
    /// break the rule that this win is the shortest (see `get`). Whatever is already stored for the position stays.
    fn put_hint(&self, key: u64, e: Entry) {
        if self.read(self.slot(key)).is_none_or(|old| old.key != key) {
            self.put(key, Entry { depth: 0, ..e });
        }
    }
    fn read(&self, i: usize) -> Option<Entry> {
        let slot = &self.slots[i];
        let data = slot.data.load(Ordering::Relaxed);
        (data & OCCUPIED != 0).then(|| unpack(slot.check.load(Ordering::Relaxed) ^ data, data))
    }
    fn write(&self, i: usize, e: Entry) {
        let data = pack(&e);
        self.slots[i].check.store(e.key ^ data, Ordering::Relaxed);
        self.slots[i].data.store(data, Ordering::Relaxed);
    }
}

/// What ends a search, whichever comes first.
pub struct Limits<'a> {
    /// Positions to look at.
    pub budget: u64,
    pub max_depth: u32,
    pub deadline: Option<Instant>,
    /// Set from another thread to end the search within about a thousand positions.
    pub stop: Option<&'a AtomicBool>,
}

fn mix(mut x: u64) -> u64 {
    x = (x ^ (x >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    x = (x ^ (x >> 27)).wrapping_mul(0x94d049bb133111eb);
    x ^ (x >> 31)
}

/// Everything that decides what can happen next, mixed into 64 bits. Two states are the same position exactly when
/// `State` says so (hands are kept sorted), so this is a hash of those fields.
fn position_key(s: &State) -> u64 {
    let boards = (s.bb[0] as u64) | ((s.bb[1] as u64) << 32);
    let rest = (s.master[0] as u64)
        | (s.master[1] as u64) << 8
        | (s.hands[0][0] as u64) << 16
        | (s.hands[0][1] as u64) << 24
        | (s.hands[1][0] as u64) << 32
        | (s.hands[1][1] as u64) << 40
        | (s.spare as u64) << 48
        | (s.turn as u64) << 56;
    mix(mix(boards) ^ rest.wrapping_mul(0x9e3779b97f4a7c15))
}

/// Forced results are scored by how many plies from the root they land, so a stored one is turned into plies from
/// the stored position and back.
fn to_tt(score: i32, ply: i32) -> i32 {
    if score >= MATE_BOUND { score + ply } else if score <= -MATE_BOUND { score - ply } else { score }
}
fn from_tt(score: i32, ply: i32) -> i32 {
    if score >= MATE_BOUND { score - ply } else if score <= -MATE_BOUND { score + ply } else { score }
}

struct Searcher<'a> {
    table: Option<&'a Table>,
    weights: &'a Weights,
    nodes: u64,
    budget: u64,
    /// A backstop for the clock. The position budget is what normally ends a search, so the same input gives the
    /// same answer; this only matters when the machine is too slow to finish the budget in time.
    deadline: Option<Instant>,
    /// Another thread's way to end the search: see `Limits::stop`.
    stop: Option<&'a AtomicBool>,
    aborted: bool,
    /// A helper thread of a search that uses several (`Weights::threads`): it only fills the table of positions.
    helper: bool,
    /// Set when the main thread has its answer, which ends the helpers.
    done: Option<&'a AtomicBool>,
    /// The game so far followed by the line being searched, current position last.
    path: Vec<State>,
    tt: Option<&'a Tt>,
    /// Counts positions scored as a repetition draw. A value that passed through one depends on the path that led
    /// there, so it is not stored: see `negamax`.
    taint: u64,
    history: Box<History>,
}

impl<'a> Searcher<'a> {
    fn new(table: Option<&'a Table>, weights: &'a Weights, budget: u64, deadline: Option<Instant>, path: Vec<State>, tt: Option<&'a Tt>) -> Self {
        Searcher {
            table, weights, nodes: 0, budget, deadline, stop: None, aborted: false, helper: false, done: None, path, tt,
            taint: 0, history: Box::new([[[0; 25]; 25]; 2]),
        }
    }

    /// Count one position and say whether the search must stop (out of positions, past the deadline, or told to).
    fn spent(&mut self) -> bool {
        self.nodes += 1;
        if self.nodes > self.budget
            || (self.nodes & 0x3ff == 0
                && (self.deadline.is_some_and(|d| Instant::now() >= d)
                    || self.stop.is_some_and(|s| s.load(Ordering::Relaxed))
                    || self.done.is_some_and(|s| s.load(Ordering::Relaxed))))
        {
            self.aborted = true;
        }
        self.aborted
    }

    /// The value, for the side that moves in `s`, of playing `m`.
    fn child_score(&mut self, s: &State, m: Move, depth: u32, alpha: i32, beta: i32, ply: i32) -> i32 {
        if self.spent() {
            return 0;
        }
        let (n, winner) = apply(s, m);
        if winner.is_some() {
            return WIN - (ply + 1);
        }
        if occurrences(&self.path, &n) + 1 >= REPETITION_LIMIT {
            self.taint += 1;
            return 0;
        }
        if let Some(table) = self.table {
            // Exact, whatever the remaining depth: the table's distance is in plies from `n`, so the
            // result lands `d` plies after the move just played, which keeps quicker wins ahead.
            match table.probe(&n) {
                Some(Value::Win(d)) => return -(WIN - (ply + 1 + d as i32)),
                Some(Value::Loss(d)) => return WIN - (ply + 1 + d as i32),
                Some(Value::Draw) => return 0,
                None => {}
            }
        }
        if depth <= 1 {
            return -self.quiet(&n, -beta, -alpha, ply + 1, self.weights.qs - 1, self.weights.evade);
        }
        self.path.push(n);
        let v = -self.negamax(&n, depth - 1, -beta, -alpha, ply + 1);
        self.path.pop();
        v
    }

    /// The value for the side to move in `s` once the lookahead has run out. With `qs` 0 this is just the evaluation.
    /// With 1 or more it first asks whether the side to move wins at once, which the evaluation cannot see, and with 2
    /// or more it also plays out captures, `left` of them in a row (the side to move may always decline them, which
    /// the evaluation stands for). A Student is gone for good once taken, so 9 or more is every capture to the end.
    /// With `evade`, a side that would lose on the spot by doing nothing does not get to decline: see `answer`.
    /// That only acts with `qs` on, because an answer is judged by whether the opponent then wins at once.
    fn quiet(&mut self, s: &State, mut alpha: i32, beta: i32, ply: i32, left: i32, evade: i32) -> i32 {
        let (me, opp) = (s.turn as usize, 1 - s.turn as usize);
        if self.weights.qs >= 1 {
            if can_win(s, me) {
                return WIN - (ply + 1);
            }
            if evade > 0 && can_win(s, opp) {
                return self.answer(s, alpha, beta, ply, left, evade);
            }
        }
        let stand = evaluate(s, self.weights);
        if left <= 0 || stand >= beta {
            return stand;
        }
        alpha = alpha.max(stand);
        let mut best = stand;
        // Captures only, read from the move tables in the order the move generator gives them (card, piece, square).
        let t = tables();
        for &card in &s.hands[me] {
            let mut pieces = s.bb[me];
            while pieces != 0 {
                let from = pieces.trailing_zeros() as u8;
                pieces &= pieces - 1;
                let mut takes = t.dest[card as usize][me][from as usize] & s.bb[opp];
                while takes != 0 {
                    let to = takes.trailing_zeros() as u8;
                    takes &= takes - 1;
                    if self.spent() {
                        return 0;
                    }
                    let (n, _) = apply(s, Move { card, from, to });
                    let v = -self.quiet(&n, -beta, -alpha, ply + 1, left - 1, evade);
                    if self.aborted {
                        return 0;
                    }
                    best = best.max(v);
                    alpha = alpha.max(best);
                    if alpha >= beta {
                        return best;
                    }
                }
            }
        }
        best
    }

    /// The end of the lookahead for a side the opponent is about to beat: its Master can be taken, or the enemy
    /// Master can step onto its arch, with a card the opponent already holds. The evaluation of such a position
    /// says little, because what it is worth depends on whether the threat can be met and at what price. So every
    /// move is tried, and each is valued as the end of the lookahead for the opponent. One that leaves the threat
    /// standing costs a single look, because the first thing asked there is whether the opponent wins at once. If
    /// nothing meets the threat the position is lost in two, which is exact.
    /// `evade` counts down so that two sides threatening each other in turn cannot keep a line going for ever.
    ///
    /// These are the only moves at the end of a line that are not captures, so they are the only ones that can
    /// bring back a position the game has had before. That is a draw whatever the opponent threatens, so it is
    /// asked first. Only the game and the line before the end need looking at: the cards take six plies to come
    /// back to the hands they were in, and `evade` is never that many (`Weights::set`), so nothing can repeat
    /// inside a run of answers.
    fn answer(&mut self, s: &State, mut alpha: i32, beta: i32, ply: i32, left: i32, evade: i32) -> i32 {
        let opp = 1 - s.turn as usize;
        let mut list = MoveList::new();
        gen_moves(s, &mut list);
        let mut best = -INF;
        for i in 0..list.len {
            if self.spent() {
                return 0;
            }
            // Never a win: `quiet` asked for that before coming here.
            let (n, _) = apply(s, list.moves[i]);
            let v = if n.bb[opp] == s.bb[opp] && occurrences(&self.path, &n) + 1 >= REPETITION_LIMIT {
                self.taint += 1;
                0
            } else {
                -self.quiet(&n, -beta, -alpha, ply + 1, left, evade - 1)
            };
            if self.aborted {
                return 0;
            }
            best = best.max(v);
            alpha = alpha.max(best);
            if alpha >= beta {
                break;
            }
        }
        best
    }

    fn negamax(&mut self, s: &State, depth: u32, mut alpha: i32, beta: i32, ply: i32) -> i32 {
        let alpha0 = alpha;
        let (mut key, mut tt_move) = (0u64, None);
        if let Some(tt) = self.tt {
            key = position_key(s);
            if let Some(e) = tt.get(key) {
                tt_move = e.mv.filter(|&m| playable(s, m));
                if e.depth as u32 >= depth {
                    let score = from_tt(e.score, ply);
                    match e.bound {
                        EXACT => return score,
                        LOWER if score >= beta => return score,
                        UPPER if score <= alpha => return score,
                        _ => {}
                    }
                }
            }
        }
        let taint_before = self.taint;
        let me = s.turn as usize;
        let mut list = MoveList::new();
        let mut generated = false;
        let mut next = 0; // the next move of `list` to try, once it is generated
        let mut tried = 0;
        let mut best = -INF;
        let mut best_move = None;
        loop {
            // The table's move goes first, before anything is generated: when it cuts the search off, which is the
            // usual case, the other moves are never needed.
            let m = match tt_move {
                Some(m) if tried == 0 => m,
                _ => {
                    if !generated {
                        gen_moves(s, &mut list);
                        order(&mut list, s, &self.history);
                        generated = true;
                    }
                    while next < list.len && Some(list.moves[next]) == tt_move {
                        next += 1;
                    }
                    if next >= list.len {
                        break;
                    }
                    next += 1;
                    list.moves[next - 1]
                }
            };
            // Only the first move gets the full window. The rest are asked one question, "is this better than the
            // best so far?", which is much cheaper to refute, and searched properly only if the answer is yes.
            let score = if tried == 0 {
                self.child_score(s, m, depth, alpha, beta, ply)
            } else {
                let v = self.child_score(s, m, depth, alpha, alpha + 1, ply);
                if !self.aborted && v > alpha && v < beta {
                    self.child_score(s, m, depth, alpha, beta, ply)
                } else {
                    v
                }
            };
            tried += 1;
            if self.aborted {
                return 0;
            }
            if score > best {
                best = score;
                best_move = Some(m);
            }
            if best > alpha {
                alpha = best;
            }
            if alpha >= beta {
                if !m.is_pass() && s.bb[1 - me] & (1 << m.to) == 0 {
                    let h = &mut self.history[me][m.from as usize][m.to as usize];
                    *h = h.saturating_add(depth * depth); // weighted by depth: a cutoff near the root saves more
                }
                break;
            }
        }
        // A value that depended on a repetition draw depends on the line that got here, and the table is keyed by
        // the position alone, so it is left out. (A stored value can still miss a repetition that only this path
        // creates: that is the usual, small, price of sharing results, and the matches show whether it matters.)
        if self.taint == taint_before {
            if let Some(tt) = self.tt {
                let bound = if best <= alpha0 { UPPER } else if best >= beta { LOWER } else { EXACT };
                let e = Entry { key, score: to_tt(best, ply), depth: depth.min(255) as u8, bound, mv: best_move, age: 0 };
                if self.helper && best.abs() >= MATE_BOUND {
                    tt.put_hint(key, e);
                } else {
                    tt.put(key, e);
                }
            }
        }
        best
    }
}

/// What to play when the budget or the clock stops a pass part-way. `now` holds the scores of the `done` moves the
/// pass finished, and `before` every move's score from the pass before (an upper bound for all but its best move).
///
/// The first move of a pass is the best move of the pass before. So if a finished move scores highest and is not a
/// forced loss, it is the best move known at the greater depth and is played. If every finished move loses by
/// force, the old best included, a move the pass did not reach is played instead, because nothing is worse than a
/// forced loss: the one that looked best in the pass before, unless that pass already showed it loses too.
fn keep_from_unfinished_pass(finished: SearchResult, moves: &[Move], now: &[i32], before: &[i32], done: usize, best_at: usize) -> SearchResult {
    if now[best_at] > -MATE_BOUND {
        return SearchResult { best: Some(moves[best_at]), score: now[best_at], ..finished };
    }
    let mut pick: Option<usize> = None;
    for i in done..moves.len() {
        if before[i] > -MATE_BOUND && pick.map_or(true, |p| before[i] > before[p]) {
            pick = Some(i);
        }
    }
    match pick {
        Some(i) => SearchResult { best: Some(moves[i]), score: before[i], ..finished },
        // Every move is known to lose, so the position is lost: the slowest of the losses this pass measured.
        None => SearchResult { best: Some(moves[best_at]), score: now[best_at], ..finished },
    }
}

/// Search the last state of `history` (the game so far, current position last)
/// with iterative deepening until `budget` positions have been looked at or
/// `max_depth` is reached or a forced result is found. The returned move is
/// from the last iteration that finished completely.
pub fn search(history: &[State], budget: u64, max_depth: u32) -> SearchResult {
    search_with_table(history, budget, max_depth, None)
}

/// As `search`, but positions covered by `table` are scored exactly from it.
pub fn search_with_table(history: &[State], budget: u64, max_depth: u32, table: Option<&Table>) -> SearchResult {
    search_full(history, budget, max_depth, table, &Weights::DEFAULT)
}

/// As `search_with_table`, with the evaluation weights chosen by the caller.
pub fn search_full(history: &[State], budget: u64, max_depth: u32, table: Option<&Table>, weights: &Weights) -> SearchResult {
    search_timed(history, budget, max_depth, table, weights, None)
}

/// As `search_full`, and also stops at `deadline` if the position budget has not run out by then, keeping the result
/// of the last depth that finished.
pub fn search_timed(
    history: &[State], budget: u64, max_depth: u32, table: Option<&Table>, weights: &Weights, deadline: Option<Instant>,
) -> SearchResult {
    let tt = if weights.tt > 0 { Some(Tt::for_budget(budget)) } else { None };
    search_core(history, table, weights, &Limits { budget, max_depth, deadline, stop: None }, tt).0
}

/// What `make` builds, and the moment `ms` from now at which a search must stop, taken only once `make` is done.
///
/// A search's clock must not pay for setting the search up. Making the kept table of positions writes 96 MB, and on
/// a busy machine that took most of a 1.4 s clock, so the first search after the table was made (the first move of
/// a session, and the first move after an endgame table is loaded or the weights change) was cut to a few plies.
/// docs/conversion-test.md, part 2, has the measurement. `search_timed` still makes its own smaller table inside
/// the clock: it is the mode for repeatable tests, which count positions and not seconds.
pub fn ready_then_deadline<T>(make: impl FnOnce() -> T, ms: Option<u64>) -> (T, Option<Instant>) {
    let made = make();
    (made, ms.map(|ms| Instant::now() + std::time::Duration::from_millis(ms)))
}

/// As `search_timed`, with the caller's table of positions, which comes back holding what this search worked out.
/// Everything that changes what a position is worth (the weights, the evaluation table, the endgame table) has to
/// start from a new table, because the stored scores were made with the old ones.
pub fn search_kept(history: &[State], table: Option<&Table>, weights: &Weights, limits: &Limits, mut tt: Tt) -> (SearchResult, Tt) {
    tt.age = tt.age.wrapping_add(1);
    let (result, tt) = search_core(history, table, weights, limits, Some(tt));
    (result, tt.expect("the table given to the search comes back"))
}

/// With `weights.threads` above 1, helper threads search the same position and share the table of positions, so the
/// main thread finds much of its tree already worked out (docs/threads.md). The answer is the main thread's. The
/// position budget and the depth limit end the search by ending the main thread, and the helpers stop with it, so
/// the node count in the reply is everything all of them looked at. Which thread gets where first depends on the
/// machine, so such a search is not repeatable: one thread is the setting for tests and fitting.
fn search_core(history: &[State], table: Option<&Table>, weights: &Weights, limits: &Limits, tt: Option<Tt>) -> (SearchResult, Option<Tt>) {
    let root = *history.last().expect("history ends with the current position");
    let mut list = MoveList::new();
    gen_moves(&root, &mut list);
    let shared = tt.as_ref();
    // Without a table of positions the helpers would have no way to pass anything on.
    let helpers = if shared.is_some() { (weights.threads - 1).max(0) as usize } else { 0 };
    let done = AtomicBool::new(false);
    let mut sr = Searcher::new(table, weights, limits.budget, limits.deadline, history.to_vec(), shared);
    sr.stop = limits.stop;
    order(&mut list, &root, &sr.history);
    // A kept table may already know the best move here, from the search of two plies ago or from thinking on the
    // opponent's time. A table made for this search is empty, so nothing changes for it.
    if let Some(tt) = sr.tt {
        let known = tt.get(position_key(&root)).and_then(|e| e.mv);
        if let Some(i) = known.and_then(|m| list.as_slice().iter().position(|&x| x == m)) {
            list.moves[..=i].rotate_right(1);
        }
    }
    let helped = AtomicU64::new(0);
    let mut result = std::thread::scope(|scope| {
        for n in 1..=helpers {
            let mut theirs = MoveList { moves: list.moves, len: list.len };
            // Each helper starts on a different order of the other moves, and every second one a ply deeper, so
            // that they spread over the tree instead of all doing the same work.
            if theirs.len > 2 {
                theirs.moves[1..theirs.len].rotate_left(n % (theirs.len - 1));
            }
            let (done, helped) = (&done, &helped);
            let spawned = std::thread::Builder::new().stack_size(16 << 20).spawn_scoped(scope, move || {
                let mut sr = Searcher::new(table, weights, u64::MAX, limits.deadline, history.to_vec(), shared);
                (sr.stop, sr.done, sr.helper) = (limits.stop, Some(done), true);
                deepen(&mut sr, &root, theirs, 1 + (n % 2) as u32, limits.max_depth);
                helped.fetch_add(sr.nodes, Ordering::Relaxed);
            });
            if spawned.is_err() {
                break; // fewer helpers than asked for is still a search
            }
        }
        let result = deepen(&mut sr, &root, list, 1, limits.max_depth);
        done.store(true, Ordering::Relaxed);
        result
    });
    result.nodes = sr.nodes + helped.load(Ordering::Relaxed);
    (result, tt)
}

/// Iterative deepening over the moves at the root, from `first_depth` until the searcher is out of work or a forced
/// result is found.
fn deepen(sr: &mut Searcher, root: &State, mut list: MoveList, first_depth: u32, max_depth: u32) -> SearchResult {
    // If not even the first pass finishes, the first move in that order is the fallback.
    let mut result = SearchResult { best: list.as_slice().first().copied(), score: 0, depth: 0, nodes: 0 };
    let mut before = [0i32; MAX_MOVES]; // every move's score in the last pass that finished
    for depth in first_depth..=max_depth.min(MAX_DEPTH) {
        let mut now = [0i32; MAX_MOVES];
        let (mut alpha, mut best_at) = (-INF, 0);
        let mut done = 0; // moves whose search finished in this pass
        for i in 0..list.len {
            let m = list.moves[i];
            // As in `negamax`: the first move gets the full window, the rest are only asked whether they beat it.
            let score = if i == 0 {
                sr.child_score(root, m, depth, alpha, INF, 0)
            } else {
                let v = sr.child_score(root, m, depth, alpha, alpha + 1, 0);
                if !sr.aborted && v > alpha { sr.child_score(root, m, depth, alpha, INF, 0) } else { v }
            };
            if sr.aborted {
                break;
            }
            now[i] = score;
            done += 1;
            if score > now[best_at] {
                best_at = i;
            }
            alpha = alpha.max(score);
        }
        if sr.aborted {
            if done > 0 {
                result = keep_from_unfinished_pass(result, list.as_slice(), &now, &before, done, best_at);
            }
            break;
        }
        result = SearchResult { best: Some(list.moves[best_at]), score: now[best_at], depth, nodes: 0 };
        // The best move goes to the front for the next pass and the others keep their order, so the best moves of
        // earlier passes stay near the front. The scores move with them.
        list.moves[..=best_at].rotate_right(1);
        now[..=best_at].rotate_right(1);
        before = now;
        if result.score.abs() >= MATE_BOUND {
            break;
        }
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::rules::{card_id, format_move, parse_state, PASS, RED};

    fn board(pieces: &[(&str, char)]) -> String {
        let mut b = ['.'; 25];
        for &(sq, ch) in pieces {
            b[crate::rules::parse_square(sq).unwrap() as usize] = ch;
        }
        b.iter().collect()
    }

    fn pos(pieces: &[(&str, char)], turn: &str) -> State {
        parse_state(&board(pieces), "Tiger,Ox", "Crane,Monkey", "Dragon", turn).unwrap()
    }

    fn best(s: &State, budget: u64, depth: u32) -> (String, SearchResult) {
        let r = search(&[*s], budget, depth);
        (format_move(r.best.unwrap()), r)
    }

    #[test]
    fn takes_a_win_in_one() {
        // Red Student on a1 captures the Master on a3 with Tiger.
        let s = pos(&[("a1", 'r'), ("e1", 'R'), ("a3", 'B')], "red");
        let (m, r) = best(&s, 100_000, 6);
        assert_eq!(m, "Tiger a1-a3");
        assert_eq!(r.score, WIN - 1);
    }

    #[test]
    fn prefers_the_quicker_win() {
        // Red can win at once with the Master stepping onto c5 (Ox forward from c4), or later by other means.
        let s = pos(&[("c4", 'R'), ("a1", 'r'), ("e5", 'B')], "red");
        let (m, r) = best(&s, 1_000_000, 6);
        assert_eq!(m, "Ox c4-c5");
        assert_eq!(r.score, WIN - 1);
    }

    /// Tiny deterministic generator, so the positions are the same on every run.
    struct Lcg(u64);
    impl Lcg {
        fn next(&mut self, n: usize) -> usize {
            self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((self.0 >> 33) as usize) % n
        }
    }

    fn wins_at_once(s: &State, m: Move) -> bool {
        apply(s, m).1 == Some(s.turn)
    }

    fn lets_opponent_win_at_once(s: &State, m: Move) -> bool {
        let (n, w) = apply(s, m);
        if w.is_some() {
            return false;
        }
        let mut l = MoveList::new();
        gen_moves(&n, &mut l);
        l.as_slice().iter().any(|&r| apply(&n, r).1 == Some(n.turn))
    }

    #[test]
    fn takes_an_immediate_win_and_never_allows_one_when_it_can_help_it() {
        let id = |n| card_id(n).unwrap();
        let mut rng = Lcg(7);
        let (mut checked_win, mut checked_safe) = (0, 0);
        for game in 0..60 {
            let mut s = State::initial(
                [id("Tiger"), id("Ox")], [id("Crane"), id("Monkey")], id("Dragon"), (game % 2) as u8,
            );
            for _ply in 0..80 {
                let mut l = MoveList::new();
                gen_moves(&s, &mut l);
                let moves: Vec<Move> = l.as_slice().to_vec();
                let r = search(&[s], 40_000, 4);
                let chosen = r.best.unwrap();
                if moves.iter().any(|&m| wins_at_once(&s, m)) {
                    assert!(wins_at_once(&s, chosen), "missed a win in one: chose {}", format_move(chosen));
                    checked_win += 1;
                    break;
                }
                if moves.iter().any(|&m| !lets_opponent_win_at_once(&s, m)) {
                    assert!(!lets_opponent_win_at_once(&s, chosen), "allowed an immediate loss: {}", format_move(chosen));
                    checked_safe += 1;
                }
                // Continue the game with a random move, so the positions vary.
                let m = moves[rng.next(moves.len())];
                let (n, w) = apply(&s, m);
                if w.is_some() {
                    break;
                }
                s = n;
            }
        }
        assert!(checked_win > 0 && checked_safe > 100, "the test must reach real positions: {checked_win} wins, {checked_safe} safe");
    }

    #[test]
    fn same_input_gives_the_same_answer() {
        let s = State::initial(
            [card_id("Tiger").unwrap(), card_id("Ox").unwrap()],
            [card_id("Crane").unwrap(), card_id("Monkey").unwrap()],
            card_id("Dragon").unwrap(),
            RED,
        );
        let a = search(&[s], 200_000, 12);
        let b = search(&[s], 200_000, 12);
        assert_eq!((a.best, a.score, a.depth, a.nodes), (b.best, b.score, b.depth, b.nodes));
        assert!(a.nodes <= 200_000 + 1, "the budget is respected: {}", a.nodes);
        assert!(a.depth >= 3, "a budget this size reaches a few plies: {}", a.depth);
    }

    #[test]
    fn a_bigger_budget_never_searches_less_deep() {
        let s = pos(&[("a1", 'r'), ("b1", 'r'), ("c1", 'R'), ("c5", 'B'), ("d5", 'b')], "red");
        let small = search(&[s], 5_000, 30);
        let large = search(&[s], 500_000, 30);
        assert!(large.depth >= small.depth);
    }

    #[test]
    fn a_repeated_position_is_scored_as_a_draw() {
        // If the move would make the position occur for the third time, the search sees 0, not the static score.
        let s = pos(&[("a1", 'R'), ("e5", 'B')], "red");
        let mut l = MoveList::new();
        gen_moves(&s, &mut l);
        let m = l.moves[0];
        let (n, _) = apply(&s, m);
        // Pretend `n` has already happened twice.
        let history = [n, s, n, s];
        let mut sr = Searcher::new(None, &Weights::DEFAULT, 1000, None, history.to_vec(), None);
        assert_eq!(sr.child_score(&s, m, 3, -INF, INF, 0), 0);
    }

    // ---- with an endgame table ----

    fn table_deal() -> [u8; 5] {
        ["Tiger", "Ox", "Crane", "Monkey", "Dragon"].map(|n| card_id(n).unwrap())
    }

    /// Live positions of a table, spread over its slices, with red to move.
    fn sample_positions(table: &Table, n: usize, seed: u64) -> Vec<State> {
        let mut rng = Lcg(seed);
        let total = table.total_states() as usize;
        let mut out = Vec::new();
        while out.len() < n {
            let x = table.unindex(rng.next(total) as u64);
            if table.probe(&x).is_some() {
                out.push(x);
            }
        }
        out
    }

    #[test]
    fn a_table_agrees_with_a_plain_search_wherever_the_plain_search_can_prove_the_result() {
        // k = 1 positions are two Masters and nothing else, so a search without any table can settle most of them.
        let (table, _) = Table::build(table_deal(), 1, 4, &|_| {});
        let (mut compared, mut skipped, mut wins, mut losses) = (0, 0, 0, 0);
        for x in sample_positions(&table, 120, 11) {
            for s in [x, crate::table::swap(&x)] {
                let plain = search(&[s], 3_000_000, 60);
                let with = search_with_table(&[s], 1_000, 60, Some(&table));
                assert!(with.score.abs() >= MATE_BOUND, "every k=1 position is decided, {s:?}");
                if plain.score.abs() < MATE_BOUND {
                    skipped += 1; // the plain search ran out of budget before it could prove anything
                    continue;
                }
                assert_eq!(with.score, plain.score, "the table and a plain search disagree on {s:?}");
                compared += 1;
                if plain.score > 0 { wins += 1 } else { losses += 1 }
            }
        }
        assert!(compared >= 150 && wins > 20 && losses > 20, "compared {compared}, skipped {skipped}, wins {wins}, losses {losses}");
    }

    #[test]
    fn the_chosen_move_is_the_one_the_table_says_is_best() {
        let (table, _) = Table::build(table_deal(), 2, 4, &|_| {});
        let (mut win, mut loss, mut draw) = (0, 0, 0);
        for x in sample_positions(&table, 400, 5) {
            let value = table.probe(&x).unwrap();
            let r = search_with_table(&[x], 1_000, 60, Some(&table));
            let m = r.best.expect("a legal move");
            let (n, winner) = apply(&x, m);
            let child = if winner.is_some() { None } else { table.probe(&n) };
            match value {
                Value::Win(d) => {
                    win += 1;
                    assert_eq!(r.score, WIN - d as i32);
                    // The quickest win: an immediate win, or a move to a position the opponent loses one ply sooner.
                    if d == 1 { assert!(winner == Some(x.turn)) } else { assert_eq!(child, Some(Value::Loss(d - 1)), "{x:?}") }
                }
                Value::Loss(d) => {
                    loss += 1;
                    assert_eq!(r.score, -(WIN - d as i32));
                    // The slowest loss: every move loses, and this one loses last.
                    assert_eq!(child, Some(Value::Win(d - 1)), "{x:?}");
                }
                Value::Draw => {
                    draw += 1;
                    assert_eq!(r.score, 0);
                    assert_eq!(child, Some(Value::Draw), "a drawn position keeps the draw: {x:?}");
                }
            }
        }
        assert!(win > 100 && loss > 20, "win {win}, loss {loss}, draw {draw}");
    }

    #[test]
    fn a_table_changes_nothing_outside_its_reach_and_stays_repeatable() {
        let (table, _) = Table::build(table_deal(), 1, 2, &|_| {});
        // The opening has far more than one piece a side, so the table is never consulted.
        let s = State::initial(
            [card_id("Tiger").unwrap(), card_id("Ox").unwrap()],
            [card_id("Crane").unwrap(), card_id("Monkey").unwrap()],
            card_id("Dragon").unwrap(),
            0,
        );
        let plain = search(&[s], 50_000, 8);
        let with = search_with_table(&[s], 50_000, 8, Some(&table));
        assert_eq!((plain.best, plain.score, plain.depth, plain.nodes), (with.best, with.score, with.depth, with.nodes));
        let again = search_with_table(&[s], 50_000, 8, Some(&table));
        assert_eq!((with.best, with.score, with.nodes), (again.best, again.score, again.nodes));
    }

    #[test]
    fn a_drawn_position_scores_as_a_draw_and_the_search_keeps_the_draw() {
        let (table, _) = Table::build(table_deal(), 2, 4, &|_| {});
        // Draws are rare (a few hundred in millions), so take them straight from the table.
        let drawn: Vec<State> = (0..table.total_states())
            .filter(|&i| table.values[i as usize] == 0)
            .map(|i| table.unindex(i))
            .filter(|x| table.probe(x) == Some(Value::Draw))
            .take(60)
            .collect();
        assert!(drawn.len() >= 30, "found {} drawn positions", drawn.len());
        for x in drawn {
            let r = search_with_table(&[x], 1_000, 60, Some(&table));
            assert_eq!(r.score, 0, "{x:?}");
            let (n, w) = apply(&x, r.best.unwrap());
            assert!(w.is_none() && table.probe(&n) == Some(Value::Draw), "the draw must be kept: {x:?}");
        }
    }

    // ---- quiescence ----

    fn with_qs(qs: i32) -> Weights {
        Weights { qs, ..Weights::DEFAULT }
    }

    #[test]
    fn looking_for_an_immediate_win_at_the_end_stops_one_move_blunders() {
        // At depth 1 the plain search cannot see the reply, so it sometimes plays a move that lets the opponent
        // win at once. With `qs` 1 it checks for that at the end of the line and avoids it whenever it can.
        let id = |n| card_id(n).unwrap();
        let mut rng = Lcg(21);
        let (mut plain_blunders, mut qs_blunders, mut checked) = (0, 0, 0);
        for game in 0..120 {
            let mut s = State::initial(
                [id("Tiger"), id("Ox")], [id("Crane"), id("Monkey")], id("Dragon"), (game % 2) as u8,
            );
            for _ply in 0..60 {
                let mut l = MoveList::new();
                gen_moves(&s, &mut l);
                let moves: Vec<Move> = l.as_slice().to_vec();
                let safe_exists = moves.iter().any(|&m| wins_at_once(&s, m) || !lets_opponent_win_at_once(&s, m));
                if safe_exists && !moves.iter().any(|&m| wins_at_once(&s, m)) {
                    for (qs, tally) in [(0, &mut plain_blunders), (1, &mut qs_blunders)] {
                        let r = search_full(&[s], 1_000_000, 1, None, &with_qs(qs));
                        if lets_opponent_win_at_once(&s, r.best.unwrap()) {
                            *tally += 1;
                        }
                    }
                    checked += 1;
                }
                let m = moves[rng.next(moves.len())];
                let (n, w) = apply(&s, m);
                if w.is_some() {
                    break;
                }
                s = n;
            }
        }
        assert!(checked > 1000, "{checked}");
        assert_eq!(qs_blunders, 0, "with the check on, a depth-1 search must never allow a win it could avoid");
        assert!(plain_blunders > 20, "the test is only meaningful if the plain search does blunder ({plain_blunders} of {checked})");
    }

    #[test]
    fn playing_out_a_capture_shows_the_recapture() {
        // Red has just taken a Student on a3 with its Student. Blue's Student on b4 takes it back with a Monkey
        // diagonal. At the end of a depth-1 line the evaluation alone would call this an even trade.
        let mut b = ['.'; 25];
        b[10] = 'r'; // a3, red Student that just captured
        b[2] = 'R'; // c1
        b[16] = 'b'; // b4, can take back on a3
        b[24] = 'B'; // e5
        let n = parse_state(&b.iter().collect::<String>(), "Ox,Dragon", "Crane,Monkey", "Tiger", "blue").unwrap();
        let mut sr = Searcher::new(None, &Weights::DEFAULT, 1000, None, vec![n], None);
        let stand = sr.quiet(&n, -INF, INF, 0, 0, 0);
        let weights = with_qs(2);
        let mut sr = Searcher::new(None, &weights, 1000, None, vec![n], None);
        let resolved = sr.quiet(&n, -INF, INF, 0, 1, 0);
        assert!(resolved >= stand + 90, "taking back a Student should be worth about 100: {stand} then {resolved}");
    }

    #[test]
    fn a_quiescence_setting_changes_nothing_when_it_is_off() {
        let s = State::initial(
            [card_id("Tiger").unwrap(), card_id("Ox").unwrap()],
            [card_id("Crane").unwrap(), card_id("Monkey").unwrap()],
            card_id("Dragon").unwrap(),
            0,
        );
        let a = search_full(&[s], 30_000, 8, None, &Weights::DEFAULT);
        let b = search(&[s], 30_000, 8);
        assert_eq!((a.best, a.score, a.nodes), (b.best, b.score, b.nodes));
    }

    #[test]
    fn the_clock_starts_only_when_the_setup_is_done() {
        // A setup that takes 200 ms must leave the whole second. Taken before the setup, the deadline would leave
        // 800 ms, so the line is drawn half way: only a 100 ms stall between two statements could cross it.
        use std::time::Duration;
        let slow = Duration::from_millis(200);
        let (made, deadline) = ready_then_deadline(|| { std::thread::sleep(slow); 7 }, Some(1000));
        let left = deadline.unwrap().saturating_duration_since(Instant::now());
        assert_eq!(made, 7);
        assert!(left > Duration::from_millis(900), "the setup was paid for by the clock: {left:?} left of 1 s");
        assert!(left <= Duration::from_millis(1000), "{left:?}");
        assert_eq!(ready_then_deadline(|| 7, None), (7, None), "no clock asked for, none started");
    }

    #[test]
    fn a_deadline_stops_a_long_search_early_and_still_returns_a_legal_move() {
        let s = State::initial(
            [card_id("Tiger").unwrap(), card_id("Ox").unwrap()],
            [card_id("Crane").unwrap(), card_id("Monkey").unwrap()],
            card_id("Dragon").unwrap(),
            0,
        );
        let started = Instant::now();
        let r = search_timed(&[s], u64::MAX / 2, 64, None, &Weights::PLAYING, Some(started + std::time::Duration::from_millis(150)));
        let took = started.elapsed();
        assert!(took < std::time::Duration::from_millis(600), "the clock stopped it: {took:?}");
        let mut l = MoveList::new();
        gen_moves(&s, &mut l);
        assert!(l.as_slice().contains(&r.best.unwrap()));
        assert!(r.depth >= 1, "it kept the result of a finished depth");
    }

    #[test]
    fn a_deadline_that_is_not_reached_changes_nothing() {
        let s = State::initial(
            [card_id("Tiger").unwrap(), card_id("Ox").unwrap()],
            [card_id("Crane").unwrap(), card_id("Monkey").unwrap()],
            card_id("Dragon").unwrap(),
            0,
        );
        let plain = search_full(&[s], 200_000, 8, None, &Weights::PLAYING);
        let far = search_timed(&[s], 200_000, 8, None, &Weights::PLAYING, Some(Instant::now() + std::time::Duration::from_secs(600)));
        assert_eq!((plain.best, plain.score, plain.depth, plain.nodes), (far.best, far.score, far.depth, far.nodes));
    }

    fn settings(tt: i32) -> Weights {
        Weights { tt, ..Weights::DEFAULT }
    }

    #[test]
    fn the_position_table_finds_the_same_forced_results_as_a_search_without_it() {
        let (table, _) = Table::build(table_deal(), 2, 4, &|_| {});
        let (mut compared, mut wins, mut losses) = (0, 0, 0);
        for x in sample_positions(&table, 200, 5) {
            for s in [x, crate::table::swap(&x)] {
                let plain = search_full(&[s], 400_000, 40, None, &settings(0));
                if plain.score.abs() < MATE_BOUND {
                    continue; // not proven within the budget: nothing to compare
                }
                let with = search_full(&[s], 400_000, 40, None, &settings(1));
                assert_eq!(with.score, plain.score, "a stored result changed a forced result in {s:?}");
                compared += 1;
                if plain.score > 0 { wins += 1 } else { losses += 1 }
            }
        }
        assert!(compared >= 100 && wins > 20 && losses > 20, "compared {compared}, wins {wins}, losses {losses}");
    }

    #[test]
    fn the_position_table_saves_positions_and_stays_repeatable() {
        let s = State::initial(
            [card_id("Tiger").unwrap(), card_id("Ox").unwrap()],
            [card_id("Crane").unwrap(), card_id("Monkey").unwrap()],
            card_id("Dragon").unwrap(),
            0,
        );
        let plain = search_full(&[s], u64::MAX / 4, 7, None, &Weights { tt: 0, ..Weights::PLAYING });
        let with = search_full(&[s], u64::MAX / 4, 7, None, &Weights { tt: 1, ..Weights::PLAYING });
        assert_eq!((plain.depth, with.depth), (7, 7));
        assert!(with.nodes * 10 < plain.nodes * 9, "to the same depth it must look at fewer positions: {} against {}", with.nodes, plain.nodes);
        let again = search_full(&[s], u64::MAX / 4, 7, None, &Weights { tt: 1, ..Weights::PLAYING });
        assert_eq!((with.best, with.score, with.nodes), (again.best, again.score, again.nodes));
        let a = search_full(&[s], 300_000, 64, None, &Weights { tt: 1, ..Weights::PLAYING });
        let b = search_full(&[s], 300_000, 64, None, &Weights { tt: 1, ..Weights::PLAYING });
        assert_eq!((a.best, a.score, a.depth, a.nodes), (b.best, b.score, b.depth, b.nodes));
        assert!(a.nodes <= 300_001);
    }

    #[test]
    fn a_stored_forced_result_is_shifted_by_how_far_from_the_root_it_is_read() {
        // A win in 10 plies from a position reached at ply 4 is a win in 12 plies from the root when the same
        // position is reached at ply 6, and the same for losses. Other scores are not shifted.
        let stored = to_tt(WIN - 14, 4);
        assert_eq!(from_tt(stored, 6), WIN - 16);
        assert_eq!(from_tt(stored, 4), WIN - 14);
        let stored_loss = to_tt(-(WIN - 14), 4);
        assert_eq!(from_tt(stored_loss, 6), -(WIN - 16));
        assert_eq!((to_tt(250, 9), from_tt(250, 3), from_tt(to_tt(-77, 5), 11)), (250, 250, -77));
    }

    #[test]
    fn a_stored_result_is_used_only_as_far_as_its_bound_and_depth_allow() {
        let s = pos(&[("a1", 'r'), ("b1", 'r'), ("c1", 'R'), ("c5", 'B'), ("d5", 'b')], "red");
        let real = {
            let mut sr = Searcher::new(None, &Weights::DEFAULT, 1_000_000, None, vec![s], None);
            sr.negamax(&s, 3, -INF, INF, 0)
        };
        let key = position_key(&s);
        let with_entry = |bound: u8, score: i32, depth: u8, alpha: i32, beta: i32| {
            let tt = Tt::for_budget(10_000);
            tt.put(key, Entry { key, score, depth, bound, mv: None, age: 0 });
            let mut sr = Searcher::new(None, &Weights::DEFAULT, 1_000_000, None, vec![s], Some(&tt));
            sr.negamax(&s, 3, alpha, beta, 0)
        };
        assert!(real.abs() < 5_000, "the real value is an ordinary score: {real}");
        // An exact result of enough depth is returned without searching, one that is not deep enough is not.
        assert_eq!(with_entry(EXACT, 7_777, 3, -INF, INF), 7_777);
        assert_eq!(with_entry(EXACT, 7_777, 2, -INF, INF), real);
        // A lower bound only ends the search when it reaches beta, an upper bound only when it is under alpha.
        assert_eq!(with_entry(LOWER, 7_777, 3, -INF, 9_000), real);
        assert_eq!(with_entry(LOWER, 7_777, 3, -INF, 7_000), 7_777);
        assert_eq!(with_entry(UPPER, -7_777, 3, -9_000, INF), real);
        assert_eq!(with_entry(UPPER, -7_777, 3, -7_000, INF), -7_777);
    }

    #[test]
    fn a_result_that_passed_through_a_repetition_is_not_stored() {
        let s = pos(&[("a1", 'R'), ("e5", 'B')], "red");
        let mut l = MoveList::new();
        gen_moves(&s, &mut l);
        let (n, _) = apply(&s, l.moves[0]);
        let tt = Tt::for_budget(10_000);
        let mut sr = Searcher::new(None, &Weights::DEFAULT, 100_000, None, vec![n, s, n, s], Some(&tt));
        sr.negamax(&s, 3, -INF, INF, 0);
        assert!(sr.taint > 0, "the search must have met the repeated position");
        assert!(tt.get(position_key(&s)).is_none(), "a value that depends on the path must not be shared");
    }

    // ---- several threads ----

    #[test]
    fn a_table_entry_comes_back_as_it_was_stored_and_a_torn_one_not_at_all() {
        let tt = Tt::kept(4);
        let cases = [
            (1u64, -INF, 0u8, EXACT, None),
            (2 << 32, INF, 255, LOWER, Some(Move { card: 15, from: 24, to: 0 })),
            (3 << 32, -(WIN - 3), 64, UPPER, Some(Move { card: 0, from: 0, to: 24 })),
            (u64::MAX, 7, 9, EXACT, Some(Move { card: 7, from: PASS, to: PASS })),
        ];
        for (key, score, depth, bound, mv) in cases {
            tt.put(key, Entry { key, score, depth, bound, mv, age: 0 });
            let e = tt.get(key).expect("just stored");
            assert_eq!((e.score, e.depth, e.bound, e.mv), (score, depth, bound, mv));
        }
        // The word of one write beside the check of another: the slot must not answer to either key.
        let (a, b) = (5u64 << 32, (5u64 << 32) | 1);
        tt.put(a, Entry { key: a, score: 11, depth: 3, bound: EXACT, mv: None, age: 0 });
        let check = tt.slots[tt.slot(a)].check.load(Ordering::Relaxed);
        tt.put(b, Entry { key: b, score: 22, depth: 3, bound: EXACT, mv: None, age: 0 });
        tt.slots[tt.slot(a)].check.store(check, Ordering::Relaxed);
        assert!(tt.get(a).is_none() && tt.get(b).is_none());
    }

    #[test]
    fn a_helpers_forced_result_is_only_a_move_to_try() {
        let tt = Tt::kept(4);
        let mv = Some(Move { card: 1, from: 2, to: 3 });
        let win = Entry { key: 9, score: WIN - 40, depth: 12, bound: EXACT, mv, age: 0 };
        tt.put_hint(9, win);
        let e = tt.get(9).unwrap();
        assert_eq!((e.depth, e.mv), (0, mv), "the move is kept and the result is not taken on trust");
        // What the main thread has proved for itself is not replaced by a helper's hint.
        tt.put(9, win);
        tt.put_hint(9, Entry { score: WIN - 60, ..win });
        let e = tt.get(9).unwrap();
        assert_eq!((e.depth, e.score), (12, WIN - 40));
    }

    fn threaded(threads: i32) -> Weights {
        Weights { threads, ..Weights::PLAYING }
    }

    #[test]
    fn several_threads_find_the_same_forced_results_as_one() {
        for (seed, history) in varied(30, 91).into_iter().enumerate() {
            let one = search_full(&history, u64::MAX / 4, 8, None, &threaded(1));
            let four = search_full(&history, u64::MAX / 4, 8, None, &threaded(4));
            // A forced win or loss within the depth is exact, so more threads must not change that it is there.
            assert_eq!(one.score >= MATE_BOUND, four.score >= MATE_BOUND, "seed {seed}: {} and {}", one.score, four.score);
            assert_eq!(one.score <= -MATE_BOUND, four.score <= -MATE_BOUND, "seed {seed}: {} and {}", one.score, four.score);
            let mut legal = MoveList::new();
            gen_moves(history.last().unwrap(), &mut legal);
            assert!(legal.as_slice().contains(&four.best.unwrap()), "seed {seed}");
        }
    }

    #[test]
    fn a_helper_stores_a_forced_result_it_searched_out_only_as_a_hint() {
        let mut seen = 0;
        for history in varied(200, 91) {
            let s = *history.last().unwrap();
            // What the search of this position leaves in the table about the position itself.
            let stored = |helper: bool| {
                let tt = Tt::for_budget(1 << 20);
                let mut sr = Searcher::new(None, &Weights::PLAYING, u64::MAX / 4, None, history.clone(), Some(&tt));
                sr.helper = helper;
                let score = sr.negamax(&s, 5, -INF, INF, 0);
                (score, tt.get(position_key(&s)).map(|e| e.depth))
            };
            let (score, depth) = stored(false);
            if score.abs() >= MATE_BOUND && depth == Some(5) {
                assert_eq!(stored(true), (score, Some(0)), "{s:?}");
                seen += 1;
            }
        }
        assert!(seen > 0, "no position with a forced result was tried");
    }

    #[test]
    fn the_helpers_look_at_positions_and_stop_when_the_main_thread_does() {
        let history = vec![varied(1, 5)[0][0]];
        let budget = 2_000_000;
        let one = search_full(&history, budget, 64, None, &threaded(1));
        assert!(one.nodes <= budget + 1, "one thread stops at its budget: {}", one.nodes);
        let started = Instant::now();
        let four = search_full(&history, budget, 64, None, &threaded(4));
        // Well past the budget, which is the main thread's alone: the helpers ran and their positions are counted.
        assert!(four.nodes > budget + budget / 10, "{}", four.nodes);
        assert!(started.elapsed().as_secs() < 20, "helpers have no budget of their own and must still end");
    }

    // ---- a table kept between searches, and a search that can be told to stop ----

    #[test]
    fn the_win_check_agrees_with_the_move_generator() {
        // `can_win` reads the move tables and never makes a move list, so it has to reach the same answer as
        // "some legal move ends the game" by itself. A Student standing on the enemy arch is the case to get right:
        // the Master cannot step onto its own piece.
        use crate::tune::{random_deal, Rng};
        let mut rng = Rng::new(77);
        let (mut checked, mut wins, mut student_on_arch) = (0u32, 0u32, 0u32);
        while checked < 300_000 {
            let mut s = random_deal(&mut rng);
            for _ in 0..80 {
                let mut list = MoveList::new();
                gen_moves(&s, &mut list);
                let by_moves = list.as_slice().iter().any(|&m| apply(&s, m).1.is_some());
                let me = s.turn as usize;
                if s.bb[me] & (1 << ARCH[1 - me]) != 0 {
                    student_on_arch += 1;
                }
                assert_eq!(can_win(&s, me), by_moves, "{s:?}");
                // And for the side that is not to move it is what that side would do with the move.
                let flipped = State { turn: 1 - s.turn, ..s };
                let mut theirs = MoveList::new();
                gen_moves(&flipped, &mut theirs);
                assert_eq!(can_win(&s, 1 - me), theirs.as_slice().iter().any(|&m| apply(&flipped, m).1.is_some()), "{s:?}");
                checked += 1;
                wins += by_moves as u32;
                let (next, winner) = apply(&s, list.moves[rng.below(list.len as u64) as usize]);
                if winner.is_some() {
                    break;
                }
                s = next;
            }
        }
        assert!(wins > 10_000 && student_on_arch > 1_000, "{wins} wins, {student_on_arch} with a piece on the enemy arch");
    }

    // ---- the end of the lookahead: captures to the end, and a side that has to answer a threat ----

    fn ending(qs: i32, evade: i32) -> Weights {
        Weights { tt: 0, qs, evade, ..Weights::PLAYING }
    }

    fn some_move_wins(s: &State) -> bool {
        let mut list = MoveList::new();
        gen_moves(s, &mut list);
        list.as_slice().iter().any(|&m| apply(s, m).1.is_some())
    }

    /// The end of the lookahead written a second time, from move lists and with no window: what `quiet` has to
    /// return. It knows nothing of repeated positions, so it is only compared where there is no game before.
    fn plain_end(s: &State, w: &Weights, ply: i32, left: i32, evade: i32) -> i32 {
        let opp = 1 - s.turn as usize;
        if w.qs >= 1 && some_move_wins(s) {
            return WIN - (ply + 1);
        }
        let mut list = MoveList::new();
        gen_moves(s, &mut list);
        if evade > 0 && some_move_wins(&State { turn: 1 - s.turn, ..*s }) {
            let mut best = -INF;
            for &m in list.as_slice() {
                let (n, winner) = apply(s, m);
                best = best.max(if winner.is_some() { WIN - (ply + 1) } else { -plain_end(&n, w, ply + 1, left, evade - 1) });
            }
            return best;
        }
        let stand = evaluate(s, w);
        if left <= 0 {
            return stand;
        }
        let mut best = stand;
        for &m in list.as_slice() {
            if !m.is_pass() && s.bb[opp] & (1 << m.to) != 0 {
                best = best.max(-plain_end(&apply(s, m).0, w, ply + 1, left - 1, evade));
            }
        }
        best
    }

    #[test]
    fn the_end_of_the_lookahead_is_what_a_plain_version_of_it_says() {
        let (mut answered, mut lost_in_two, mut cut) = (0, 0, 0);
        for (qs, evade) in [(1, 0), (2, 0), (9, 0), (2, 1), (2, 2), (9, 1), (9, 2), (9, 4)] {
            let w = ending(qs, evade);
            for path in varied(400, 100 + (qs * 10 + evade) as u64) {
                let s = *path.last().unwrap();
                let mut sr = Searcher::new(None, &w, u64::MAX / 4, None, Vec::new(), None);
                let want = plain_end(&s, &w, 0, qs - 1, evade);
                assert_eq!(sr.quiet(&s, -INF, INF, 0, qs - 1, evade), want, "qs {qs} evade {evade} in {s:?}");
                assert!(sr.path.is_empty() && !sr.aborted);
                if evade > 0 && can_win(&s, 1 - s.turn as usize) && !can_win(&s, s.turn as usize) {
                    answered += 1;
                    lost_in_two += (want == -(WIN - 2)) as i32;
                }
                // With a window that does not hold the value it must still land on the right side of it.
                for (alpha, beta) in [(want - 40, want + 40), (want, want + 1), (want - 1, want), (want + 10, want + 60), (want - 60, want - 10)] {
                    let got = sr.quiet(&s, alpha, beta, 0, qs - 1, evade);
                    if want <= alpha {
                        assert!(got <= alpha, "{got} for {want} in ({alpha}, {beta}), {s:?}");
                        cut += 1;
                    } else if want >= beta {
                        assert!(got >= beta, "{got} for {want} in ({alpha}, {beta}), {s:?}");
                        cut += 1;
                    } else {
                        assert_eq!(got, want, "in ({alpha}, {beta}), {s:?}");
                    }
                }
            }
        }
        assert!(answered > 150 && lost_in_two > 20 && cut > 5000, "{answered} answered, {lost_in_two} lost in two, {cut} cut");
    }

    #[test]
    fn standing_still_under_a_threat_is_what_the_setting_stops() {
        // The point of it, on positions where the side to move is about to lose and has nothing that meets the
        // threat: without the setting the end of the line is the evaluation, with it the loss is seen.
        let (mut seen, mut hopeless) = (0, 0);
        for path in varied(3000, 41) {
            let s = *path.last().unwrap();
            let (me, opp) = (s.turn as usize, 1 - s.turn as usize);
            if can_win(&s, me) || !can_win(&s, opp) {
                continue;
            }
            seen += 1;
            let mut list = MoveList::new();
            gen_moves(&s, &mut list);
            if !list.as_slice().iter().all(|&m| can_win(&apply(&s, m).0, opp)) {
                continue;
            }
            hopeless += 1;
            let (off, on) = (ending(2, 0), ending(2, 1));
            let mut sr = Searcher::new(None, &off, u64::MAX / 4, None, Vec::new(), None);
            assert!(sr.quiet(&s, -INF, INF, 0, 1, 0).abs() < MATE_BOUND);
            let mut sr = Searcher::new(None, &on, u64::MAX / 4, None, Vec::new(), None);
            assert_eq!(sr.quiet(&s, -INF, INF, 0, 1, 1), -(WIN - 2));
        }
        assert!(seen > 300 && hopeless > 30, "{seen} under a threat, {hopeless} with nothing that meets it");
    }

    #[test]
    fn an_answer_that_brings_the_position_back_a_third_time_is_a_draw() {
        // A move that is not a capture can repeat a position, and that ends the game as a draw whatever the
        // opponent was about to do. Here the game is made to have had the position after such a move twice already.
        let w = ending(2, 1);
        let (mut tried, mut changed) = (0, 0);
        for path in varied(3000, 43) {
            let s = *path.last().unwrap();
            let (me, opp) = (s.turn as usize, 1 - s.turn as usize);
            if can_win(&s, me) || !can_win(&s, opp) {
                continue;
            }
            let mut list = MoveList::new();
            gen_moves(&s, &mut list);
            // What each move is worth with no game before, by the plain version.
            let worth: Vec<i32> = list.as_slice().iter().map(|&m| -plain_end(&apply(&s, m).0, &w, 1, 1, 0)).collect();
            for (i, &m) in list.as_slice().iter().enumerate() {
                let n = apply(&s, m).0;
                if m.is_pass() || n.bb[opp] != s.bb[opp] {
                    continue; // a capture cannot repeat anything
                }
                let want = worth.iter().enumerate().map(|(j, &v)| if j == i { 0 } else { v }).max().unwrap();
                let mut sr = Searcher::new(None, &w, u64::MAX / 4, None, vec![n, n], None);
                assert_eq!(sr.quiet(&s, -INF, INF, 0, 1, 1), want, "{m:?} in {s:?}");
                assert!(sr.taint > 0, "a value that came through a repetition must not be stored as the position's own");
                let mut once = Searcher::new(None, &w, u64::MAX / 4, None, vec![n], None);
                assert_eq!(once.quiet(&s, -INF, INF, 0, 1, 1), *worth.iter().max().unwrap(), "had once before is no draw yet");
                tried += 1;
                changed += (want != *worth.iter().max().unwrap()) as i32;
            }
            if tried > 400 {
                break;
            }
        }
        assert!(tried > 400 && changed > 100, "{tried} tried, {changed} where the draw changed the value");
    }

    #[test]
    fn the_cards_cannot_come_back_to_the_same_hands_in_under_six_plies() {
        // `answer` does not look for a repeat inside a run of answers, and `MAX_EVADE` is what makes that safe. A
        // position can only come back with the same side to move and the same cards in the same hands, and every
        // ply, a pass included, trades one card of the mover for the spare one.
        fn back(hands: [[u8; 2]; 2], spare: u8, turn: usize, plies: u32, found: &mut Vec<u32>) {
            let sorted = |h: [u8; 2]| if h[0] < h[1] { h } else { [h[1], h[0]] };
            if plies > 0 && turn == 0 && sorted(hands[0]) == [0, 1] && sorted(hands[1]) == [2, 3] && spare == 4 {
                found.push(plies);
            }
            if plies == 6 {
                return;
            }
            for i in 0..2 {
                let mut h = hands;
                let played = std::mem::replace(&mut h[turn][i], spare);
                back(h, played, 1 - turn, plies + 1, found);
            }
        }
        let mut found = Vec::new();
        back([[0, 1], [2, 3]], 4, 0, 0, &mut found);
        assert!(!found.is_empty() && found.iter().all(|&p| p == 6), "{found:?}");
        assert!((crate::eval::MAX_EVADE as u32) < 6);
    }

    #[test]
    fn a_forced_result_the_fuller_ending_announces_is_one_a_plain_search_confirms() {
        // The fuller ending lets a shallow search announce a win or a loss that a search of the same depth without
        // it leaves open. Each of those is checked by a search without it that goes as deep as the announced
        // result: it has to find a forced result for the same side, at least as soon.
        let plain = Weights { tt: 1, qs: 1, evade: 0, ..Weights::PLAYING };
        let (mut announced, mut wins, mut losses, mut too_deep) = (0, 0, 0, 0);
        for (qs, evade, depth, n, seed) in [(2, 2, 1, 3000, 51), (2, 2, 2, 2000, 52), (9, 1, 2, 2000, 53), (9, 3, 1, 3000, 54)] {
            let w = ending(qs, evade);
            for path in varied(n, seed) {
                let r = search_full(&path, u64::MAX / 4, depth, None, &w);
                if r.score.abs() < MATE_BOUND || search_full(&path, u64::MAX / 4, depth, None, &ending(qs, 0)).score.abs() >= MATE_BOUND {
                    continue;
                }
                let plies = WIN - r.score.abs();
                if plies > 9 {
                    too_deep += 1; // not confirmed here: it would take too long
                    continue;
                }
                announced += 1;
                let check = search_full(&path, u64::MAX / 4, plies as u32, None, &plain);
                if r.score > 0 {
                    wins += 1;
                    assert!(check.score >= r.score, "{} announced, {} found, {:?}", r.score, check.score, path.last());
                } else {
                    losses += 1;
                    assert!(check.score <= r.score, "{} announced, {} found, {:?}", r.score, check.score, path.last());
                }
            }
        }
        assert!(
            announced > 200 && wins > 150 && losses > 25 && too_deep < announced / 10,
            "{announced} announced past the depth, {wins} wins, {losses} losses, {too_deep} too deep to confirm"
        );
    }

    fn limits(budget: u64, max_depth: u32) -> Limits<'static> {
        Limits { budget, max_depth, deadline: None, stop: None }
    }

    /// Paths that end in a position where a search 6 deep is still open.
    fn open_paths(n: usize, seed: u64) -> Vec<Vec<State>> {
        varied(8 * n, seed)
            .into_iter()
            .filter(|p| search_full(p, u64::MAX / 4, 6, None, &Weights::PLAYING).score.abs() < MATE_BOUND)
            .take(n)
            .collect()
    }

    #[test]
    fn a_kept_table_carries_one_search_into_the_next() {
        let w = Weights::PLAYING;
        let (mut first_nodes, mut again_nodes) = (0, 0);
        for path in open_paths(6, 21) {
            let (first, tt) = search_kept(&path, None, &w, &limits(u64::MAX / 4, 7), Tt::kept(18));
            let (again, tt) = search_kept(&path, None, &w, &limits(u64::MAX / 4, 7), tt);
            assert_eq!(again.depth, 7);
            assert_eq!(tt.age, 2, "each search counts, or nothing in the table would ever be old");
            first_nodes += first.nodes;
            again_nodes += again.nodes;
        }
        assert!(again_nodes * 10 < first_nodes, "{again_nodes} positions the second time, {first_nodes} the first");
    }

    #[test]
    fn a_table_made_for_one_search_never_ages() {
        // Whatever the rule for old entries is, it must not touch the table a plain search makes for itself:
        // that is what keeps a plain search a function of its input.
        let tt = Tt::for_budget(1 << 14);
        assert_eq!(tt.age, 0);
        let w = Weights::PLAYING;
        for path in open_paths(3, 5) {
            let a = search_full(&path, 150_000, 64, None, &w);
            let b = search_full(&path, 150_000, 64, None, &w);
            assert_eq!((a.best, a.score, a.depth, a.nodes), (b.best, b.score, b.depth, b.nodes));
        }
    }

    #[test]
    fn a_forced_result_from_an_earlier_search_is_only_a_hint() {
        let mut tt = Tt::kept(4);
        let (key, other, lost) = ((3u64 << 32) | 1, (5u64 << 32) | 1, (7u64 << 32) | 1); // three positions, three slots
        let m = Some(Move { card: 0, from: 1, to: 2 });
        tt.put(key, Entry { key, score: WIN - 9, depth: 12, bound: EXACT, mv: m, age: 0 });
        tt.put(other, Entry { key: other, score: 250, depth: 12, bound: EXACT, mv: m, age: 0 });
        tt.put(lost, Entry { key: lost, score: -(WIN - 8), depth: 12, bound: EXACT, mv: m, age: 0 });
        assert_eq!(tt.get(key).unwrap().depth, 12, "in the search that proved it, it is taken as it is");
        tt.age += 1;
        let later = tt.get(key).unwrap();
        assert_eq!((later.depth, later.mv), (0, m), "later it only names the move to try first");
        assert_eq!(tt.get(key).unwrap().depth, 0, "and asking twice does not make it trusted");
        assert_eq!(tt.get(other).unwrap().depth, 12, "an ordinary score is kept as it is");
        assert_eq!(tt.get(lost).unwrap().depth, 0, "a forced loss is proved again too, or the slowest one could be missed");
        tt.put(key, Entry { key, score: WIN - 7, depth: 3, bound: EXACT, mv: m, age: 0 });
        assert_eq!(tt.get(key).unwrap().depth, 3, "once this search has proved it again, it is trusted again");
    }

    #[test]
    fn a_win_found_with_a_kept_table_never_gets_further_away() {
        // The side that has a forced win plays it out with a kept table against the best defence. Every search must
        // still see the win, and no later than the plies left of the first announcement.
        let w = Weights::PLAYING;
        let mut played_out = 0;
        for path in varied(400, 77) {
            if played_out == 4 {
                break;
            }
            let start = *path.last().unwrap();
            let first = search_full(&[start], 300_000, 64, None, &w);
            let announced = WIN - first.score;
            if !(5..=11).contains(&announced) {
                continue;
            }
            let me = start.turn;
            let mut game = crate::game::Game::new(start);
            let mut tt = Tt::kept(18);
            while !game.over() {
                let done = game.moves.len() as i32;
                assert!(done < announced, "the win was announced in {announced} plies and {done} have been played");
                let m = if game.state().turn == me {
                    let (r, back) = search_kept(&game.states, None, &w, &limits(300_000, 64), tt);
                    tt = back;
                    assert!(r.score >= MATE_BOUND, "the win went out of sight after {done} plies: {}", r.score);
                    assert!(WIN - r.score <= announced - done, "{} plies to go after {done}, announced {announced}", WIN - r.score);
                    r.best.unwrap()
                } else {
                    search_full(&game.states, 300_000, 64, None, &w).best.unwrap()
                };
                game.play(m).unwrap();
            }
            let winner = if me == RED { crate::game::Outcome::Red } else { crate::game::Outcome::Blue };
            assert!(game.outcome == Some(winner), "the side with the forced win did not win");
            played_out += 1;
        }
        assert_eq!(played_out, 4, "not enough forced wins among the test positions");
    }

    #[test]
    fn a_search_stops_when_it_is_told_to() {
        let path = open_paths(1, 9).remove(0);
        let stop = AtomicBool::new(true);
        // 50 million positions is some ten seconds: long enough to tell, short enough to fail and not hang.
        let told = Limits { budget: 50_000_000, max_depth: 64, deadline: None, stop: Some(&stop) };
        let (r, _) = search_kept(&path, None, &Weights::PLAYING, &told, Tt::kept(12));
        assert!(r.nodes <= 1024, "it looked at {} positions after being told to stop", r.nodes);
        assert!(r.best.is_some(), "it still names a move");
        stop.store(false, Ordering::Relaxed);
        let (r, _) = search_kept(&path, None, &Weights::PLAYING, &Limits { budget: 20_000, ..told }, Tt::kept(12));
        assert!(r.nodes > 20_000 && r.depth >= 3, "with the flag down it runs to its budget");
    }

    #[test]
    fn an_entry_two_searches_have_left_alone_gives_way_and_one_still_in_use_does_not() {
        let (a, b) = ((3u64 << 32) | 1, (3u64 << 32) | 2); // two positions that share a slot
        let deep = Entry { key: a, score: 5, depth: 20, bound: EXACT, mv: None, age: 0 };
        let shallow = Entry { key: b, score: 9, depth: 2, bound: EXACT, mv: None, age: 0 };
        let holder = |tt: &Tt| tt.read(tt.slot(a)).unwrap().key;
        let mut tt = Tt::kept(4);
        assert_eq!(tt.slot(a), tt.slot(b));
        tt.put(a, deep);
        tt.put(b, shallow);
        assert_eq!(holder(&tt), a, "in the same search the deeper result keeps the slot");
        tt.age += 1;
        tt.put(b, shallow);
        assert_eq!(holder(&tt), a, "and in the search after it");
        tt.age += 1;
        tt.put(b, shallow);
        assert_eq!(holder(&tt), b, "two searches on, with nothing having used it, it gives way");
        // Looking an entry up counts as using it.
        let mut tt = Tt::kept(4);
        tt.put(a, deep);
        tt.age += 1;
        assert!(tt.get(a).is_some());
        tt.age += 1;
        tt.put(b, shallow);
        assert_eq!(holder(&tt), a);
    }

    // ---- the core of the search: ordering, the null window, the table's move, the unfinished pass ----

    /// Positions from random play on random deals, each with the game that led to it (the search needs the path for
    /// the repetition rule).
    fn varied(n: usize, seed: u64) -> Vec<Vec<State>> {
        let mut rng = Lcg(seed);
        let mut out = Vec::new();
        while out.len() < n {
            let mut cards: Vec<u8> = (0..16).collect();
            for i in 0..5 {
                let j = i + rng.next(16 - i);
                cards.swap(i, j);
            }
            let mut path = vec![State::initial([cards[0], cards[1]], [cards[2], cards[3]], cards[4], rng.next(2) as u8)];
            let stop = 1 + rng.next(40);
            for _ in 0..stop {
                let s = *path.last().unwrap();
                let mut l = MoveList::new();
                gen_moves(&s, &mut l);
                let (next, winner) = apply(&s, l.moves[rng.next(l.len)]);
                if winner.is_some() {
                    break;
                }
                path.push(next);
            }
            out.push(path);
        }
        out
    }

    /// 2 for a move that wins at once, 1 for a capture, 0 for the rest, read off the rules and not off bitboards.
    fn class(s: &State, m: Move) -> u8 {
        let (n, winner) = apply(s, m);
        if winner == Some(s.turn) {
            2
        } else if n.bb[1 - s.turn as usize].count_ones() < s.bb[1 - s.turn as usize].count_ones() {
            1
        } else {
            0
        }
    }

    #[test]
    fn moves_are_tried_wins_first_then_captures_then_quiet_moves_by_history() {
        let mut rng = Lcg(77);
        let (mut with_win, mut with_capture, mut reordered) = (0, 0, 0);
        for path in varied(600, 1) {
            let s = *path.last().unwrap();
            let mut history: Box<History> = Box::new([[[0; 25]; 25]; 2]);
            for side in 0..2 {
                for from in 0..25 {
                    for to in 0..25 {
                        history[side][from][to] = rng.next(4) as u32 * 100; // many ties, to check the order is stable
                    }
                }
            }
            let mut list = MoveList::new();
            gen_moves(&s, &mut list);
            let generated: Vec<Move> = list.as_slice().to_vec();
            order(&mut list, &s, &history);
            let key = |m: Move| {
                let quiet = if m.is_pass() { 0 } else { history[s.turn as usize][m.from as usize][m.to as usize] };
                (class(&s, m), if class(&s, m) == 0 { quiet } else { 0 })
            };
            // The same moves, sorted by (class, history) from high to low, with ties left in the generator's order.
            let mut expected = generated.clone();
            expected.sort_by(|a, b| key(*b).cmp(&key(*a))); // a stable sort
            assert_eq!(list.as_slice(), &expected[..], "{s:?}");
            with_win += generated.iter().any(|&m| class(&s, m) == 2) as i32;
            with_capture += generated.iter().any(|&m| class(&s, m) == 1) as i32;
            reordered += (generated != expected) as i32;
        }
        assert!(with_win > 20 && with_capture > 100 && reordered > 300, "{with_win} {with_capture} {reordered}");
    }

    #[test]
    fn a_move_read_from_the_table_is_accepted_only_if_it_is_legal_in_this_position() {
        let (mut legal, mut refused) = (0u64, 0u64);
        for path in varied(300, 2) {
            let s = *path.last().unwrap();
            let mut list = MoveList::new();
            gen_moves(&s, &mut list);
            for card in 0..16u8 {
                for from in 0..25u8 {
                    for to in 0..25u8 {
                        let m = Move { card, from, to };
                        let is_legal = list.as_slice().contains(&m);
                        assert_eq!(playable(&s, m), is_legal, "{m:?} in {s:?}");
                        if is_legal { legal += 1 } else { refused += 1 }
                    }
                }
            }
            assert!(!playable(&s, Move { card: s.hands[s.turn as usize][0], from: crate::rules::PASS, to: crate::rules::PASS }));
        }
        assert!(legal > 2000 && refused > 1_000_000, "{legal} legal, {refused} refused");
    }

    /// Minimax with no pruning, no ordering and no table, written separately from `negamax`. Whatever the search
    /// does to save work, this is the value it has to return.
    fn minimax(sr: &mut Searcher, s: &State, depth: u32, ply: i32) -> i32 {
        let mut list = MoveList::new();
        gen_moves(s, &mut list);
        let mut best = -INF;
        for &m in list.as_slice() {
            let (n, winner) = apply(s, m);
            let v = if winner.is_some() {
                WIN - (ply + 1)
            } else if occurrences(&sr.path, &n) + 1 >= REPETITION_LIMIT {
                0
            } else if depth <= 1 {
                -sr.quiet(&n, -INF, INF, ply + 1, sr.weights.qs - 1, sr.weights.evade)
            } else {
                sr.path.push(n);
                let v = -minimax(sr, &n, depth - 1, ply + 1);
                sr.path.pop();
                v
            };
            best = best.max(v);
        }
        best
    }

    #[test]
    fn the_search_returns_the_value_of_a_minimax_with_no_pruning() {
        // Both endings by name and not as `PLAYING`, so that changing what the computer plays leaves each covered.
        let one_capture = Weights { tt: 0, qs: 2, evade: 0, ..Weights::PLAYING };
        let fuller = Weights { tt: 0, qs: 9, evade: 2, ..Weights::PLAYING };
        let (mut checked, mut decided, mut nonzero) = (0, 0, 0);
        for (weights, depth, n, seed) in
            [(&one_capture, 4, 120, 3), (&Weights::DEFAULT, 4, 60, 4), (&one_capture, 5, 16, 5), (&fuller, 4, 60, 6)]
        {
            for path in varied(n, seed) {
                let s = *path.last().unwrap();
                let r = search_full(&path, u64::MAX / 4, depth, None, weights);
                // A forced result ends the search at the depth that found it, so that is the depth to compare at.
                let mut sr = Searcher::new(None, weights, u64::MAX / 4, None, path.clone(), None);
                assert_eq!(r.score, minimax(&mut sr, &s, r.depth, 0), "depth {} in {s:?}", r.depth);
                // The same again one level down, where the window is not the full one.
                let mut inner = Searcher::new(None, weights, u64::MAX / 4, None, path.clone(), None);
                assert_eq!(inner.negamax(&s, 3, -INF, INF, 0), minimax(&mut sr, &s, 3, 0), "{s:?}");
                checked += 1;
                decided += (r.score.abs() >= MATE_BOUND) as i32;
                nonzero += (r.score != 0) as i32;
            }
        }
        assert!(checked == 256 && decided > 15 && nonzero > 200, "{checked} checked, {decided} decided, {nonzero} not zero");
    }

    #[test]
    fn quiet_moves_that_cut_the_search_off_are_remembered() {
        let s = State::initial(
            [card_id("Tiger").unwrap(), card_id("Ox").unwrap()],
            [card_id("Crane").unwrap(), card_id("Monkey").unwrap()],
            card_id("Dragon").unwrap(),
            RED,
        );
        let mut sr = Searcher::new(None, &Weights::DEFAULT, u64::MAX / 4, None, vec![s], None);
        sr.negamax(&s, 6, -INF, INF, 0);
        let credited: usize = sr.history.iter().flatten().flatten().filter(|&&h| h > 0).count();
        assert!(credited > 10, "only {credited} quiet moves were ever credited");
    }

    #[test]
    fn the_table_of_positions_can_use_every_slot() {
        // It once took the slot from the low bits of a key whose lowest bit was always set: only odd slots, half the
        // table, were ever used.
        let tt = Tt::for_budget(1 << 14);
        assert_eq!(tt.slots.len(), 1 << 13);
        let mut used = vec![false; tt.slots.len()];
        for path in varied(400, 6) {
            for s in path {
                used[tt.slot(position_key(&s))] = true;
            }
        }
        let even = used.iter().step_by(2).filter(|&&u| u).count();
        let odd = used.iter().skip(1).step_by(2).filter(|&&u| u).count();
        assert!(even > 1000 && odd > 1000, "{even} even slots and {odd} odd slots used of {}", used.len());
    }

    #[test]
    fn an_unfinished_pass_is_used_as_far_as_it_is_known_to_be_right() {
        let mut list = MoveList::new();
        gen_moves(&pos(&[("a1", 'r'), ("b1", 'r'), ("c1", 'R'), ("c5", 'B'), ("d5", 'b')], "red"), &mut list);
        let moves = &list.as_slice()[..4];
        let finished = SearchResult { best: Some(moves[0]), score: 30, depth: 7, nodes: 0 };
        let loss = |plies: i32| -(WIN - plies);
        let keep = |now: [i32; 2], before: [i32; 4], best_at: usize| {
            let r = keep_from_unfinished_pass(finished, moves, &now, &before, 2, best_at);
            assert_eq!(r.depth, 7, "the depth reported is still the last one that finished");
            (moves.iter().position(|&m| Some(m) == r.best).unwrap(), r.score)
        };
        // A later move turned out better than the old best: it is played.
        assert_eq!(keep([10, 50], [30, 20, 0, 5], 1), (1, 50));
        // The old best is still the best of what was reached: it stays, with its score at the greater depth.
        assert_eq!(keep([10, -20], [30, 20, 0, 5], 0), (0, 10));
        // A forced win found part-way is a forced win whatever the other moves do.
        assert_eq!(keep([10, WIN - 9], [30, 20, 0, 5], 1), (1, WIN - 9));
        // Everything reached loses by force, so the most promising move that was not reached is played instead.
        assert_eq!(keep([loss(8), loss(4)], [30, 20, -40, 5], 0), (3, 5));
        // A move the pass before already showed to lose is no refuge.
        assert_eq!(keep([loss(8), loss(4)], [30, 20, -40, loss(3)], 0), (2, -40));
        // Nothing left that is not a forced loss: the slowest loss that was measured.
        assert_eq!(keep([loss(4), loss(8)], [30, 20, loss(5), loss(3)], 1), (1, loss(8)));
    }

    #[test]
    fn a_search_stopped_part_way_through_a_pass_plays_what_that_pass_found() {
        // Without the table of positions a move's value at a given depth does not depend on what was searched before
        // it, so the choice can be checked from outside: when the stopped search plays a different move from the one
        // the last finished pass chose, that move must be the better of the two one ply deeper.
        let weights = Weights { tt: 0, ..Weights::PLAYING };
        let (mut stopped, mut changed, mut refuge) = (0, 0, 0);
        for path in varied(600, 8) {
            let root = *path.last().unwrap();
            let r = search_full(&path, 20_000, 64, None, &weights);
            if r.nodes < 20_000 || r.depth == 0 {
                continue; // a forced result ended it before the budget did
            }
            stopped += 1;
            let finished = search_full(&path, u64::MAX / 4, r.depth, None, &weights);
            assert_eq!(finished.depth, r.depth);
            if finished.best == r.best {
                continue;
            }
            changed += 1;
            let value = |m: Move| Searcher::new(None, &weights, u64::MAX / 4, None, path.clone(), None).child_score(&root, m, r.depth + 1, -INF, INF, 0);
            let (old, new) = (value(finished.best.unwrap()), value(r.best.unwrap()));
            if old <= -MATE_BOUND {
                // The old best loses by force and the move played is one the pass had not reached. Nothing is
                // promised about it: it may lose too, even sooner. In 2,171 stopped searches this happened 5 times,
                // and the move played escaped the forced loss in 2 of them and lost at least as fast in 3.
                refuge += 1;
            } else {
                assert!(new > old, "played a move worth {new} over one worth {old} in {root:?}");
                assert_eq!(r.score, new, "the score reported is the played move's, one ply deeper");
            }
        }
        assert!(stopped > 150 && changed >= 10, "{stopped} searches stopped by the budget, {changed} changed their move, {refuge} left a forced loss");
    }
}
