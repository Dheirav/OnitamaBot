//! The tuned evaluation: a table of scores fitted from game results (tune.rs), in place of hand-picked weights.
//!
//! From the side to move, a position scores "mine minus theirs" of:
//!   - a score for each piece, by whether it is a Student or the Master and by its square;
//!   - an extra score for each piece, again by kind and square, for each of the two cards its owner holds. What a
//!     piece is worth on a square depends on where its owner's cards can take it, and one number per square
//!     cannot say that;
//!   - the three terms the hand-made evaluation had (attack on the Master, mobility, safe Master steps);
//! plus a constant for having the move.
//!
//! Every number comes in two versions, `full` for a board with all eight Students and `bare` for a board with none,
//! and a position uses the mix that matches the Students left. Two versions and a straight line between them is
//! far fewer numbers to fit than one table per Student count, and what a square is worth changes gradually.
//!
//! Squares are read from the owner's seat, the same way a card is: a1 is the left corner of the owner's own back
//! rank. So one table serves both colours, with blue's squares turned half a turn.
//!
//! The game is the same seen in a mirror, left to right, if the cards are mirrored too (Frog and Rabbit, Goose and
//! Rooster, Horse and Ox, Eel and Cobra swap, the rest are their own mirror image). The fit uses that: a number and
//! its mirror twin are one parameter, a "slot". The table on disk is written out in full, so it can be read and
//! changed by hand without knowing about slots.

use crate::cards_data::{MOVES, NAMES, N_CARDS};
use crate::eval::term_diffs;
use crate::rules::{card_id, State};
use std::fmt;
use std::sync::OnceLock;

/// Index 0 scores every piece. Index `1 + card` is the extra for a piece whose owner holds that card.
pub const WHO: usize = 1 + N_CARDS;
pub const KINDS: [&str; 2] = ["student", "master"];
pub const ANCHORS: [&str; 2] = ["full", "bare"];
pub const TERMS: [&str; 4] = ["tempo", "atk_master", "mobility", "escapes"];
/// Students on a full board, which is also the number of steps between the two versions of a number.
pub const FULL: usize = 8;

/// Students left on the board, both colours together. Both Masters are on the board in any position that is scored.
pub fn students(s: &State) -> usize {
    (s.pieces() as usize).saturating_sub(2).min(FULL)
}

/// A square as its owner sees it.
#[inline]
pub fn seat(side: usize, sq: u8) -> usize {
    if side == 0 { sq as usize } else { 24 - sq as usize }
}

pub fn mirror_square(sq: usize) -> usize {
    sq / 5 * 5 + 4 - sq % 5
}

/// The card whose moves are this card's seen in a mirror, which is the card itself when it is symmetric.
pub fn mirror_card(card: usize) -> usize {
    let sorted = |mut v: Vec<(i8, i8)>| {
        v.sort_unstable();
        v
    };
    let flipped = sorted(MOVES[card].iter().map(|&(forward, right)| (forward, -right)).collect());
    (0..N_CARDS).find(|&c| sorted(MOVES[c].to_vec()) == flipped).expect("every card's mirror image is in the set")
}

/// Which parameter of the fit each number of the table belongs to.
pub struct Layout {
    /// `sq[who][kind][square]`
    pub sq: [[[u16; 25]; 2]; WHO],
    pub term: [u16; 4],
    pub slots: usize,
    /// True for the slots of the per-card extras, which the fit pulls toward zero.
    pub card: Vec<bool>,
}

pub fn layout() -> &'static Layout {
    static L: OnceLock<Layout> = OnceLock::new();
    L.get_or_init(|| {
        const NONE: u16 = u16::MAX;
        let mut sq = [[[NONE; 25]; 2]; WHO];
        let mut card = Vec::new();
        for who in 0..WHO {
            let twin_who = if who == 0 { 0 } else { 1 + mirror_card(who - 1) };
            for kind in 0..2 {
                for at in 0..25 {
                    // A mirror twin met earlier already has the slot. Otherwise this number opens one.
                    let twin = sq[twin_who][kind][mirror_square(at)];
                    sq[who][kind][at] = if twin != NONE {
                        twin
                    } else {
                        card.push(who != 0);
                        (card.len() - 1) as u16
                    };
                }
            }
        }
        let mut term = [0u16; 4];
        for t in term.iter_mut() {
            card.push(false);
            *t = (card.len() - 1) as u16;
        }
        Layout { sq, term, slots: card.len(), card }
    })
}

/// One position as the fit sees it: (slot, count) pairs, mine counted up and theirs counted down. Returns the
/// Students left, which sets the mix of each slot's two versions. `Pst::score` must agree with `model` on this,
/// and a test holds them together, so what is fitted is what is played.
pub fn features(s: &State, out: &mut Vec<(u16, i8)>) -> usize {
    out.clear();
    let l = layout();
    let me = s.turn as usize;
    for (side, sign) in [(me, 1i8), (1 - me, -1i8)] {
        let mut pieces = s.bb[side];
        while pieces != 0 {
            let at = pieces.trailing_zeros() as u8;
            pieces &= pieces - 1;
            let kind = (at == s.master[side]) as usize;
            let sq = seat(side, at);
            out.push((l.sq[0][kind][sq], sign));
            for &c in &s.hands[side] {
                out.push((l.sq[1 + c as usize][kind][sq], sign));
            }
        }
    }
    out.push((l.term[0], 1));
    let d = term_diffs(s);
    for i in 0..3 {
        if d[i] != 0 {
            out.push((l.term[1 + i], d[i] as i8));
        }
    }
    students(s)
}

/// The fit's value of a position, in units of log-odds that the side to move wins. `theta` has two numbers per
/// slot, full then bare.
pub fn model(theta: &[f64], students: usize, feats: &[(u16, i8)]) -> f64 {
    let (full, bare) = (students as f64 / FULL as f64, (FULL - students) as f64 / FULL as f64);
    feats.iter().map(|&(slot, n)| n as f64 * (theta[2 * slot as usize] * full + theta[2 * slot as usize + 1] * bare)).sum()
}

/// The table as it is fitted and stored: the two versions of every number, in points.
#[derive(Clone, PartialEq, Debug)]
pub struct Anchors {
    sq: Vec<i32>,
    /// `term[anchor][term]`
    pub term: [[i32; 4]; 2],
    /// Points per unit of log-odds: a score of this many points is odds of e to 1 that the side to move wins.
    pub scale: f64,
}

impl Anchors {
    pub fn zero() -> Anchors {
        Anchors { sq: vec![0; 2 * WHO * 2 * 25], term: [[0; 4]; 2], scale: 100.0 }
    }

    fn index(anchor: usize, who: usize, kind: usize, sq: usize) -> usize {
        ((anchor * WHO + who) * 2 + kind) * 25 + sq
    }

    pub fn get(&self, anchor: usize, who: usize, kind: usize, sq: usize) -> i32 {
        self.sq[Self::index(anchor, who, kind, sq)]
    }

    pub fn set(&mut self, anchor: usize, who: usize, kind: usize, sq: usize, value: i32) {
        self.sq[Self::index(anchor, who, kind, sq)] = value;
    }

    /// From the fit's parameters, each times `scale` and rounded to a whole point.
    pub fn from_params(theta: &[f64], scale: f64) -> Anchors {
        let l = layout();
        assert_eq!(theta.len(), 2 * l.slots);
        let points = |slot: u16, anchor: usize| (theta[2 * slot as usize + anchor] * scale).round() as i32;
        let mut a = Anchors { scale, ..Anchors::zero() };
        for anchor in 0..2 {
            for who in 0..WHO {
                for kind in 0..2 {
                    for sq in 0..25 {
                        a.set(anchor, who, kind, sq, points(l.sq[who][kind][sq], anchor));
                    }
                }
            }
            for t in 0..4 {
                a.term[anchor][t] = points(l.term[t], anchor);
            }
        }
        a
    }

    /// Lines of `scale N`, `sq <base or card> <student|master> <full|bare> <25 numbers, a1 to e5>` and
    /// `term <name> <full> <bare>`. Anything not listed is zero. `#` starts a comment.
    pub fn parse(text: &str) -> Result<Anchors, String> {
        let mut a = Anchors::zero();
        for (n, line) in text.lines().enumerate() {
            let line = line.split('#').next().unwrap_or("").trim();
            if line.is_empty() {
                continue;
            }
            let w: Vec<&str> = line.split_whitespace().collect();
            let bad = |what: &str| format!("line {}: {what}", n + 1);
            let whole = |t: &str| t.parse::<i32>().map_err(|_| bad(&format!("{t:?} is not a whole number")));
            match w[0] {
                "scale" if w.len() == 2 => {
                    a.scale = w[1].parse().map_err(|_| bad("scale needs a number"))?;
                }
                "sq" if w.len() == 4 + 25 => {
                    let who = if w[1] == "base" { 0 } else { 1 + card_id(w[1]).ok_or(bad("unknown card"))? as usize };
                    let kind = KINDS.iter().position(|&k| k == w[2]).ok_or(bad("student or master"))?;
                    let anchor = ANCHORS.iter().position(|&k| k == w[3]).ok_or(bad("full or bare"))?;
                    for sq in 0..25 {
                        a.set(anchor, who, kind, sq, whole(w[4 + sq])?);
                    }
                }
                "term" if w.len() == 4 => {
                    let t = TERMS.iter().position(|&k| k == w[1]).ok_or(bad("unknown term"))?;
                    a.term[0][t] = whole(w[2])?;
                    a.term[1][t] = whole(w[3])?;
                }
                _ => return Err(bad("expected scale, sq or term with the right number of values")),
            }
        }
        Ok(a)
    }

    /// The inverse of `parse`. Rows that are all zero are left out.
    pub fn to_text(&self, header: &str) -> String {
        let mut out = String::new();
        for line in header.lines() {
            out.push_str(&format!("# {line}\n"));
        }
        out.push_str(&format!("scale {}\n", self.scale));
        for who in 0..WHO {
            for kind in 0..2 {
                for anchor in 0..2 {
                    let row: Vec<i32> = (0..25).map(|sq| self.get(anchor, who, kind, sq)).collect();
                    if row.iter().all(|&v| v == 0) {
                        continue;
                    }
                    let name = if who == 0 { "base" } else { NAMES[who - 1] };
                    let numbers: Vec<String> = row.iter().map(|v| v.to_string()).collect();
                    out.push_str(&format!("sq {name} {} {} {}\n", KINDS[kind], ANCHORS[anchor], numbers.join(" ")));
                }
            }
        }
        for t in 0..4 {
            if self.term[0][t] != 0 || self.term[1][t] != 0 {
                out.push_str(&format!("term {} {} {}\n", TERMS[t], self.term[0][t], self.term[1][t]));
            }
        }
        out
    }
}

/// The table as the search uses it: every number already mixed for each count of Students left.
#[derive(PartialEq)]
pub struct Pst {
    /// `val[students][who][kind][square]`
    val: Box<[[[[i16; 25]; 2]; WHO]; FULL + 1]>,
    term: [[i32; 4]; FULL + 1],
    pub scale: f64,
    tag: u32,
}

/// Short on purpose: this is what the `weights` reply and the saved games show, and it says which table played.
impl fmt::Debug for Pst {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "Pst(#{:08x})", self.tag)
    }
}

/// `full` with `students` of the eight Students on the board, `bare` with none, a straight line between.
fn mix(full: i32, bare: i32, students: usize) -> i32 {
    let x = full * students as i32 + bare * (FULL - students) as i32;
    if x >= 0 { (x + 4) / 8 } else { -((-x + 4) / 8) }
}

impl Pst {
    pub fn new(a: &Anchors) -> Result<Pst, String> {
        let mut val = Box::new([[[[0i16; 25]; 2]; WHO]; FULL + 1]);
        let mut term = [[0i32; 4]; FULL + 1];
        let mut tag = 0x811c9dc5u32;
        let mut stir = |v: i32| {
            for b in v.to_le_bytes() {
                tag = (tag ^ b as u32).wrapping_mul(0x01000193);
            }
        };
        for n in 0..=FULL {
            for who in 0..WHO {
                for kind in 0..2 {
                    for sq in 0..25 {
                        let v = mix(a.get(0, who, kind, sq), a.get(1, who, kind, sq), n);
                        val[n][who][kind][sq] = i16::try_from(v).map_err(|_| format!("{v} points is out of range"))?;
                        stir(v);
                    }
                }
            }
            for t in 0..4 {
                term[n][t] = mix(a.term[0][t], a.term[1][t], n);
                stir(term[n][t]);
            }
        }
        Ok(Pst { val, term, scale: a.scale, tag })
    }

    pub fn load(path: &std::path::Path) -> Result<Pst, String> {
        let text = std::fs::read_to_string(path).map_err(|e| format!("{}: {e}", path.display()))?;
        Pst::new(&Anchors::parse(&text)?)
    }

    /// The table compiled into the engine, `rust/data/pst.txt`.
    pub fn built_in() -> &'static Pst {
        static P: OnceLock<Pst> = OnceLock::new();
        P.get_or_init(|| {
            let a = Anchors::parse(include_str!("../data/pst.txt")).expect("rust/data/pst.txt parses");
            Pst::new(&a).expect("rust/data/pst.txt is in range")
        })
    }

    /// The evaluation, from the side to move.
    pub fn score(&self, s: &State) -> i32 {
        let n = students(s);
        let (me, opp) = (s.turn as usize, 1 - s.turn as usize);
        let (val, term) = (&self.val[n], &self.term[n]);
        let mut score = term[0] + side_sum(val, s, me) - side_sum(val, s, opp);
        // What each side can reach is the slow part, so a table that gives these terms no weight skips it.
        if term[1] != 0 || term[2] != 0 || term[3] != 0 {
            let d = term_diffs(s);
            score += term[1] * d[0] + term[2] * d[1] + term[3] * d[2];
        }
        score
    }
}

fn side_sum(val: &[[[i16; 25]; 2]; WHO], s: &State, side: usize) -> i32 {
    let (all, first, second) = (&val[0], &val[1 + s.hands[side][0] as usize], &val[1 + s.hands[side][1] as usize]);
    let mut sum = 0i32;
    let mut pieces = s.bb[side];
    while pieces != 0 {
        let at = pieces.trailing_zeros() as u8;
        pieces &= pieces - 1;
        let kind = (at == s.master[side]) as usize;
        let sq = seat(side, at);
        sum += all[kind][sq] as i32 + first[kind][sq] as i32 + second[kind][sq] as i32;
    }
    sum
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::eval::{evaluate, Weights};
    use crate::rules::{apply, gen_moves, MoveList};
    use crate::table::swap;
    use crate::tune::{random_deal, Rng};

    /// Positions from random play on random deals, so every card, both kinds of piece and every Student count occur.
    fn positions(n: usize, seed: u64) -> Vec<State> {
        let mut rng = Rng::new(seed);
        let mut out = Vec::new();
        while out.len() < n {
            let mut s = random_deal(&mut rng);
            for _ in 0..60 {
                out.push(s);
                let mut list = MoveList::new();
                gen_moves(&s, &mut list);
                let (next, winner) = apply(&s, list.moves[rng.below(list.len as u64) as usize]);
                if winner.is_some() {
                    break;
                }
                s = next;
            }
        }
        out.truncate(n);
        out
    }

    /// Whole parameters that are multiples of 8, so the mix of the two versions is exact and tests can ask for
    /// equality.
    fn random_params(seed: u64) -> Vec<f64> {
        let mut rng = Rng::new(seed);
        (0..2 * layout().slots).map(|_| (rng.below(41) as f64 - 20.0) * 8.0).collect()
    }

    /// The position seen in a mirror, left to right, cards included.
    fn mirrored(s: &State) -> State {
        let flip = |bb: u32| (0..25).filter(|&sq| bb & (1 << sq) != 0).fold(0u32, |acc, sq| acc | 1 << mirror_square(sq));
        let hand = |h: [u8; 2]| {
            let (a, b) = (mirror_card(h[0] as usize) as u8, mirror_card(h[1] as usize) as u8);
            if a <= b { [a, b] } else { [b, a] }
        };
        State {
            bb: [flip(s.bb[0]), flip(s.bb[1])],
            master: [mirror_square(s.master[0] as usize) as u8, mirror_square(s.master[1] as usize) as u8],
            hands: [hand(s.hands[0]), hand(s.hands[1])],
            spare: mirror_card(s.spare as usize) as u8,
            turn: s.turn,
        }
    }

    #[test]
    fn mirror_twins_share_a_slot_and_nothing_else_does() {
        let l = layout();
        // 15 squares up to mirror image for each kind, for the base and for each of the 8 symmetric cards. The
        // 4 mirror pairs of cards have 25 squares a kind for each pair. Then the 4 terms.
        assert_eq!(l.slots, 2 * 15 + 8 * 2 * 15 + 4 * 2 * 25 + 4);
        assert_eq!(l.card.iter().filter(|&&c| c).count(), 8 * 2 * 15 + 4 * 2 * 25);
        let frog = 1 + card_id("Frog").unwrap() as usize;
        let rabbit = 1 + card_id("Rabbit").unwrap() as usize;
        let tiger = 1 + card_id("Tiger").unwrap() as usize;
        assert_eq!(l.sq[frog][0][0], l.sq[rabbit][0][4]); // Frog on a1 is Rabbit on e1
        assert_ne!(l.sq[frog][0][0], l.sq[frog][0][4]); // but Frog on a1 is not Frog on e1
        assert_eq!(l.sq[tiger][1][10], l.sq[tiger][1][14]); // Tiger is its own mirror image
        assert_ne!(l.sq[tiger][0][10], l.sq[tiger][1][10]); // a Student is not a Master
        assert_ne!(l.sq[0][0][7], l.sq[tiger][0][7]);
        assert_eq!(mirror_card(card_id("Goose").unwrap() as usize), card_id("Rooster").unwrap() as usize);
        assert_eq!(mirror_card(card_id("Horse").unwrap() as usize), card_id("Ox").unwrap() as usize);
        assert_eq!(mirror_card(card_id("Eel").unwrap() as usize), card_id("Cobra").unwrap() as usize);
    }

    #[test]
    fn the_engine_scores_exactly_what_the_fit_models() {
        // The fit sees a position as `features` and values it with `model`. The search values it with `Pst::score`.
        // If these two ever differ, the search is playing a table that nobody fitted.
        for seed in [1, 2] {
            let theta = random_params(seed);
            let pst = Pst::new(&Anchors::from_params(&theta, 1.0)).unwrap();
            let mut feats = Vec::new();
            for s in positions(3000, 10 + seed) {
                let n = features(&s, &mut feats);
                assert_eq!(pst.score(&s) as f64, model(&theta, n, &feats), "{s:?}");
            }
        }
    }

    #[test]
    fn a_position_scores_the_same_from_the_other_side_of_the_table() {
        // Holds for any table at all, because a square is read from its owner's seat.
        let mut rng = Rng::new(5);
        let mut a = Anchors::zero();
        for v in a.sq.iter_mut() {
            *v = rng.below(400) as i32 - 200;
        }
        a.term = [[7, 40, 3, 10], [-3, 25, 5, 2]];
        let pst = Pst::new(&a).unwrap();
        for s in positions(3000, 6) {
            assert_eq!(pst.score(&s), pst.score(&swap(&s)), "{s:?}");
        }
    }

    #[test]
    fn a_position_and_its_mirror_image_score_the_same_under_a_fitted_table() {
        let pst = Pst::new(&Anchors::from_params(&random_params(3), 1.0)).unwrap();
        let mut differs = 0;
        for s in positions(3000, 7) {
            let m = mirrored(&s);
            assert_eq!(pst.score(&s), pst.score(&m), "{s:?}");
            differs += (m != s) as usize;
        }
        assert!(differs > 2500, "the mirror image should nearly always be a different position");
    }

    #[test]
    fn a_flat_table_is_material_and_the_three_terms() {
        // Ties the new evaluation to the old one where they overlap: 100 a piece everywhere, no card extras, and
        // the hand-made weights for the terms.
        let mut a = Anchors::zero();
        for anchor in 0..2 {
            for kind in 0..2 {
                for sq in 0..25 {
                    a.set(anchor, 0, kind, sq, 100);
                }
            }
            a.term[anchor] = [0, 40, 3, 10];
        }
        let pst = Pst::new(&a).unwrap();
        let old = Weights { race: 0, qs: 0, tt: 0, ..Weights::PLAYING };
        for s in positions(3000, 8) {
            assert_eq!(pst.score(&s), evaluate(&s, &old), "{s:?}");
        }
    }

    #[test]
    fn the_two_versions_are_mixed_by_the_students_left() {
        assert_eq!((mix(80, 0, 8), mix(80, 0, 0), mix(80, 0, 4), mix(80, 0, 2)), (80, 0, 40, 20));
        assert_eq!((mix(-80, 0, 4), mix(3, 0, 4), mix(-3, 0, 4), mix(4, 0, 1)), (-40, 2, -2, 1)); // halves round away from zero
        let s = positions(1, 9)[0];
        assert_eq!(students(&s), 8);
        let mut one_left = s;
        one_left.bb = [1 << s.master[0], 1 << s.master[1] | 1 << 12];
        assert_eq!(students(&one_left), 1);
    }

    #[test]
    fn a_table_survives_being_written_and_read_back() {
        let a = Anchors::from_params(&random_params(4), 1.0);
        let text = a.to_text("two lines\nof header");
        assert!(text.starts_with("# two lines\n# of header\nscale 1\n"));
        assert_eq!(Anchors::parse(&text).unwrap(), a);
        assert_eq!(Anchors::parse("# nothing\n\n").unwrap(), Anchors::zero());
        for bad in ["sq base student full 1 2 3", "sq Unicorn student full ", "term speed 1 2", "scale", "hello"] {
            let line = if bad.ends_with(' ') { format!("{bad}{}", "0 ".repeat(25)) } else { bad.to_string() };
            assert!(Anchors::parse(&line).is_err(), "{line:?} should be refused");
        }
    }

    #[test]
    fn the_table_compiled_into_the_engine_loads_and_can_be_told_from_another() {
        let built_in = Pst::built_in();
        let other = Pst::new(&Anchors::from_params(&random_params(4), 1.0)).unwrap();
        assert_ne!(format!("{built_in:?}"), format!("{other:?}"));
        assert!(format!("{built_in:?}").starts_with("Pst(#"));
        let mut w = Weights::PLAYING;
        assert!(w.pst.is_none());
        w.set("pst", 1).unwrap();
        assert_eq!(w.pst, Some(built_in));
        w.set("pst", 0).unwrap();
        assert_eq!(w, Weights::PLAYING);
    }

    #[test]
    fn with_a_table_set_the_evaluation_is_the_table_and_not_the_weights() {
        let table: &'static Pst = Box::leak(Box::new(Pst::new(&Anchors::from_params(&random_params(4), 1.0)).unwrap()));
        let with = Weights { pst: Some(table), ..Weights::PLAYING };
        let mut differ = 0;
        for s in positions(300, 9) {
            assert_eq!(evaluate(&s, &with), table.score(&s));
            differ += (evaluate(&s, &with) != evaluate(&s, &Weights::PLAYING)) as usize;
        }
        assert!(differ > 250, "a random table should nearly never agree with the weights: {differ} of 300");
    }
}
