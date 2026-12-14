//! The evaluation: a weighted sum of a few named terms, all from the side to move.
//!
//! Every term is "mine minus theirs", so the score flips sign when the sides swap, and a position and its
//! half-turn mirror (`table::swap`) score the same. The default weights are the first evaluation this engine had
//! (material and the Master race). `PLAYING` is what the computer opponent uses.
//!
//! Attacks are read from the cards a side holds *now*. After the other side moves, the hand a side holds is the
//! same two cards, because the exchange only changes the hand of the player who just moved. So "what I attack"
//! in a position is exactly what I could capture on my next turn if nothing moves out of the way.
//!
//! Eight more terms were tried and removed on 10 Dec 2026, because matches showed no gain from any of them
//! (docs/evaluation-experiments.md, docs/ENGINE-AUDIT.md). The source before the removal is in
//! archive/2026-12-10-before-cleanup.tar.gz.

use crate::pst::Pst;
use crate::rules::{tables, State, ARCH};

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Weights {
    /// Per piece (Master included).
    pub material: i32,
    /// Per step by which the own Master is closer to the enemy arch than the enemy Master is to ours.
    pub race: i32,
    /// If a card in hand could capture the enemy Master now (minus the same for the other side). With `qs` on, a
    /// position where the side to move can take the Master is already scored as a win, so at the end of a line this
    /// only ever counts against the side to move: "my Master is attacked".
    pub atk_master: i32,
    /// Per legal move with the cards in hand.
    pub mobility: i32,
    /// Per square the Master could move to with the cards in hand where no enemy piece could take it.
    pub escapes: i32,
    /// Not a weight but a search setting kept here so one `weights` command sets both: 0 off, 1 look for an
    /// immediate win for the side to move at the end of the lookahead, 2 or more also play out captures that deep.
    pub qs: i32,
    /// Another search setting: 1 keeps a table of positions already searched (see search.rs), 0 does not.
    pub tt: i32,
    /// Another search setting, for the end of the lookahead: a side that would lose on the spot if it did nothing
    /// may not stand on the evaluation and has to look at all its moves, at most this many times in one line.
    /// 0 is off (see `Searcher::answer` in search.rs). `MAX_EVADE` is the most it may be.
    pub evade: i32,
    /// Another search setting: how many threads search at once (see `search_core` in search.rs). 1 keeps a search
    /// a function of its input.
    pub threads: i32,
    /// When set, this fitted table is the whole evaluation and the five weights above are not used (see pst.rs).
    /// `qs` and `tt` still apply, because they are about the search.
    pub pst: Option<&'static Pst>,
}

/// A run of answers this long cannot bring a position back, because the cards need six plies to return to the hands
/// they were in. The search relies on that (`Searcher::answer`), and two was already as good as six in matches.
pub const MAX_EVADE: i32 = 5;
/// The most threads a search may use.
pub const MAX_THREADS: i32 = 64;

impl Weights {
    pub const DEFAULT: Weights =
        Weights { material: 100, race: 6, atk_master: 0, mobility: 0, escapes: 0, qs: 0, tt: 0, evade: 0, threads: 1, pst: None };

    /// What the computer opponent plays with. The four terms were chosen by matches against the first evaluation
    /// (docs/evaluation-experiments.md) and the weights are first guesses that won, not tuned values.
    /// The end of the lookahead (`qs: 9, evade: 2`: every capture, and a threatened side answers, twice in a line)
    /// is from matches against the Java engine (docs/capture-search.md). Until 11 Dec 2026 it was `qs: 2, evade: 0`.
    pub const PLAYING: Weights =
        Weights { material: 100, race: 6, atk_master: 40, mobility: 3, escapes: 10, qs: 9, tt: 1, evade: 2, threads: 1, pst: None };

    pub fn set(&mut self, name: &str, value: i32) -> Result<(), String> {
        if name == "pst" {
            // 1 is the table compiled into the engine. Another table comes in through the `pst` command.
            self.pst = if value != 0 { Some(Pst::built_in()) } else { None };
            return Ok(());
        }
        if name == "evade" && !(0..=MAX_EVADE).contains(&value) {
            return Err(format!("evade is 0 to {MAX_EVADE}, not {value}"));
        }
        if name == "threads" && !(1..=MAX_THREADS).contains(&value) {
            return Err(format!("threads is 1 to {MAX_THREADS}, not {value}"));
        }
        let slot = match name {
            "material" => &mut self.material,
            "race" => &mut self.race,
            "atk_master" => &mut self.atk_master,
            "mobility" => &mut self.mobility,
            "escapes" => &mut self.escapes,
            "qs" => &mut self.qs,
            "tt" => &mut self.tt,
            "evade" => &mut self.evade,
            "threads" => &mut self.threads,
            _ => return Err(format!("unknown weight {name:?}")),
        };
        *slot = value;
        Ok(())
    }
}

impl Default for Weights {
    fn default() -> Self {
        Weights::DEFAULT
    }
}

fn chebyshev(a: u8, b: u8) -> i32 {
    let (ax, ay, bx, by) = ((a % 5) as i32, (a / 5) as i32, (b % 5) as i32, (b / 5) as i32);
    (ax - bx).abs().max((ay - by).abs())
}

/// What one side could do with the two cards it holds.
struct Reach {
    /// Squares its pieces could land on, own pieces' squares included: the squares it covers, where a capture
    /// would be answered by a recapture.
    cover: u32,
    /// Legal moves (landing on an own piece is not one).
    moves: i32,
    /// Some card in hand could capture the enemy Master.
    hits_master: bool,
}

fn reach(s: &State, side: usize) -> Reach {
    let t = tables();
    let (own, enemy_master) = (s.bb[side], s.master[1 - side]);
    let (mut squares, mut cover, mut moves) = (0u32, 0u32, 0i32);
    for &card in &s.hands[side] {
        let mut pieces = own;
        while pieces != 0 {
            let sq = pieces.trailing_zeros() as usize;
            pieces &= pieces - 1;
            let all = t.dest[card as usize][side][sq];
            let d = all & !own;
            moves += d.count_ones() as i32;
            squares |= d;
            cover |= all;
        }
    }
    Reach { cover, moves, hits_master: squares & (1 << enemy_master) != 0 }
}

/// Squares the Master of `side` could step to where nothing of the enemy's could take it.
fn safe_steps(s: &State, side: usize, enemy: &Reach) -> i32 {
    let t = tables();
    let mut dests = 0u32;
    for &card in &s.hands[side] {
        dests |= t.dest[card as usize][side][s.master[side] as usize];
    }
    (dests & !s.bb[side] & !enemy.cover).count_ones() as i32
}

/// The three terms that need what each side can reach, each "mine minus theirs" for the side to move: a card in hand
/// could take the Master, legal moves, and squares the Master could step to in safety. The fitted table weighs
/// the same three, so this is the one place they are defined.
pub fn term_diffs(s: &State) -> [i32; 3] {
    let (me, opp) = (s.turn as usize, 1 - s.turn as usize);
    let (mine, theirs) = (reach(s, me), reach(s, opp));
    [
        mine.hits_master as i32 - theirs.hits_master as i32,
        mine.moves - theirs.moves,
        safe_steps(s, me, &theirs) - safe_steps(s, opp, &mine),
    ]
}

pub fn evaluate(s: &State, w: &Weights) -> i32 {
    if let Some(table) = w.pst {
        return table.score(s);
    }
    let me = s.turn as usize;
    let opp = 1 - me;
    let material = s.bb[me].count_ones() as i32 - s.bb[opp].count_ones() as i32;
    let race = chebyshev(s.master[opp], ARCH[me]) - chebyshev(s.master[me], ARCH[opp]);
    let mut score = w.material * material + w.race * race;
    // What each side can reach is the slow part, so it is worked out once, and only when a term needs it.
    if w.atk_master != 0 || w.mobility != 0 || w.escapes != 0 {
        let (mine, theirs) = (reach(s, me), reach(s, opp));
        score += w.atk_master * (mine.hits_master as i32 - theirs.hits_master as i32);
        score += w.mobility * (mine.moves - theirs.moves);
        if w.escapes != 0 {
            score += w.escapes * (safe_steps(s, me, &theirs) - safe_steps(s, opp, &mine));
        }
    }
    score
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::rules::{card_id, gen_moves, parse_state, MoveList, State};
    use crate::table::{swap, Table};

    struct Lcg(u64);
    impl Lcg {
        fn next(&mut self, n: usize) -> usize {
            self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((self.0 >> 33) as usize) % n
        }
    }

    fn positions(n: usize) -> Vec<State> {
        // Positions from k = 3 slices cover every term, and the full opening covers the crowded case.
        let deal = ["Tiger", "Ox", "Crane", "Monkey", "Dragon"].map(|c| card_id(c).unwrap());
        let t = Table::layout(deal, 3);
        let mut rng = Lcg(3);
        let mut out = vec![State::initial([deal[3], deal[4]], [deal[0], deal[1]], deal[2], 0)];
        while out.len() < n {
            let x = t.unindex(rng.next(t.total_states() as usize) as u64);
            out.push(x);
            out.push(swap(&x));
        }
        out
    }

    #[test]
    fn the_search_settings_are_set_by_name_and_evade_is_capped() {
        let mut w = Weights::DEFAULT;
        w.set("qs", 9).unwrap();
        w.set("evade", 2).unwrap();
        assert_eq!((w.qs, w.evade), (9, 2));
        assert!(w.set("evade", MAX_EVADE + 1).is_err() && w.set("evade", -1).is_err());
        assert_eq!(w.evade, 2, "a refused value changes nothing");
        w.set("evade", MAX_EVADE).unwrap();
        assert!(w.set("nonsense", 1).is_err());
    }

    fn everything_on() -> Weights {
        Weights { material: 100, race: 6, atk_master: 200, mobility: 3, escapes: 8, qs: 0, tt: 0, evade: 0, threads: 1, pst: None }
    }

    fn only(name: &str, value: i32) -> Weights {
        let mut w = Weights { material: 0, race: 0, ..Weights::DEFAULT };
        w.set(name, value).unwrap();
        w
    }

    #[test]
    fn the_default_weights_are_the_original_evaluation() {
        for s in positions(2000) {
            let me = s.turn as usize;
            let opp = 1 - me;
            let original = 100 * (s.bb[me].count_ones() as i32 - s.bb[opp].count_ones() as i32)
                + 6 * (chebyshev(s.master[opp], ARCH[me]) - chebyshev(s.master[me], ARCH[opp]));
            assert_eq!(evaluate(&s, &Weights::DEFAULT), original);
        }
    }

    #[test]
    fn a_position_and_its_mirror_score_the_same_with_every_term_on() {
        // If a term mixed up which side owns a card or which way is forward, this is where it shows.
        for s in positions(4000) {
            assert_eq!(evaluate(&s, &everything_on()), evaluate(&swap(&s), &everything_on()), "{s:?}");
            assert_eq!(evaluate(&s, &Weights::PLAYING), evaluate(&swap(&s), &Weights::PLAYING), "{s:?}");
        }
    }

    #[test]
    fn each_term_alone_is_mirror_symmetric_and_actually_changes_the_score() {
        for name in ["atk_master", "mobility", "escapes"] {
            let w = only(name, 7);
            let mut moved = 0;
            for s in positions(2000) {
                let v = evaluate(&s, &w);
                assert_eq!(v, evaluate(&swap(&s), &w), "{name} on {s:?}");
                moved += (v != 0) as i32;
            }
            assert!(moved > 100, "{name} never changed the score ({moved} of 2000 positions)");
        }
    }

    #[test]
    fn attacking_the_enemy_master_scores_for_the_attacker() {
        // Red Student on c3 holds Tiger (two squares forward), which lands on c5 where the blue Master stands.
        let mut b = ['.'; 25];
        b[12] = 'r'; // c3
        b[2] = 'R'; // c1
        b[22] = 'B'; // c5
        b[4] = 'b'; // e1
        let board: String = b.iter().collect();
        let w = only("atk_master", 100);
        let red = parse_state(&board, "Tiger,Ox", "Crane,Monkey", "Dragon", "red").unwrap();
        let blue = parse_state(&board, "Tiger,Ox", "Crane,Monkey", "Dragon", "blue").unwrap();
        assert_eq!(evaluate(&red, &w), 100, "red to move, red attacks the Master and blue does not");
        assert_eq!(evaluate(&blue, &w), -100, "the same board seen by blue is bad for blue");
        assert_eq!(evaluate(&swap(&red), &w), 100);
    }

    #[test]
    fn mobility_is_the_move_generators_count_for_each_side() {
        // The move generator is checked against the Python rules engine, so it is an independent count.
        let count = |s: &State| {
            let mut l = MoveList::new();
            gen_moves(s, &mut l);
            l.as_slice().iter().filter(|m| !m.is_pass()).count() as i32
        };
        let w = only("mobility", 1);
        let mut differing = 0;
        for s in positions(3000) {
            let other = State { turn: 1 - s.turn, ..s };
            assert_eq!(evaluate(&s, &w), count(&s) - count(&other), "{s:?}");
            differing += (count(&s) != count(&other)) as i32;
        }
        assert!(differing > 1000, "the two sides must often have different counts: {differing}");
    }

    #[test]
    fn escapes_counts_the_masters_safe_squares_worked_out_by_hand() {
        // Red: Master c1, Student c3, holding Tiger and Ox. Blue: Master c5, Student d3, holding Crane and Monkey.
        // Red Master can step to c2 or d1 (Ox). The blue Student on d3 reaches c2 with a Monkey diagonal, so only d1
        // is safe: 1. Blue Master can step to c4 (Crane), b4 or d4 (Monkey). The red Student on c3 reaches c4 with
        // Ox, so b4 and d4 are safe: 2.
        let mut b = ['.'; 25];
        b[2] = 'R'; // c1
        b[12] = 'r'; // c3
        b[22] = 'B'; // c5
        b[13] = 'b'; // d3
        let board: String = b.iter().collect();
        let w = only("escapes", 100);
        let red = parse_state(&board, "Tiger,Ox", "Crane,Monkey", "Dragon", "red").unwrap();
        let blue = parse_state(&board, "Tiger,Ox", "Crane,Monkey", "Dragon", "blue").unwrap();
        assert_eq!(evaluate(&red, &w), 100 * (1 - 2));
        assert_eq!(evaluate(&blue, &w), 100 * (2 - 1));
    }
}
