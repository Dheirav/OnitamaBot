//! Fitting the evaluation table (pst.rs) from game results.
//!
//! Two parts. `play_game` makes the data: the engine plays itself from a random deal and a few random opening moves,
//! and every position is kept with the result the game ended in. `fit` then finds the table under which "the side
//! to move went on to win" is predicted best. That is a logistic regression: a position's score is a sum of table
//! entries, the chance of a win is the logistic curve of that score, and the fit lowers the average surprise at the
//! results (the log loss). The loss has one lowest point, so the result does not depend on where the fit starts.
//!
//! The method is the standard one for tuning a chess evaluation from game results. The numbers are ours: they come
//! from this engine's own games and from nothing else.
//!
//! Everything here is fixed by its seed and its inputs. The fit adds up its work in blocks of a fixed size and in
//! a fixed order, so the number of threads changes the speed and not the answer.

use crate::cards_data::N_CARDS;
use crate::eval::Weights;
use crate::game::{Game, Outcome};
use crate::pst::{features, layout, FULL};
use crate::rules::{gen_moves, MoveList, State};
use crate::search::{search_timed, MAX_DEPTH};

/// SplitMix64: small, fast, and the same on every machine.
pub struct Rng(u64);

impl Rng {
    pub fn new(seed: u64) -> Rng {
        Rng(seed)
    }

    pub fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9e3779b97f4a7c15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94d049bb133111eb);
        z ^ (z >> 31)
    }

    /// A whole number from 0 up to but not including `n`, for `n` below 2^32.
    pub fn below(&mut self, n: u64) -> u64 {
        ((self.next() >> 32) * n) >> 32
    }

    /// A number from 0 up to but not including 1.
    pub fn unit(&mut self) -> f64 {
        (self.next() >> 11) as f64 / (1u64 << 53) as f64
    }
}

/// The starting position of a random deal of five of the sixteen cards. The spare's stamp picks who moves first, as
/// in the real game.
pub fn random_deal(rng: &mut Rng) -> State {
    let mut cards: Vec<u8> = (0..N_CARDS as u8).collect();
    for i in 0..5 {
        let j = i + rng.below((N_CARDS - i) as u64) as usize;
        cards.swap(i, j);
    }
    State::initial([cards[0], cards[1]], [cards[2], cards[3]], cards[4], State::first_player_for(cards[4]))
}

pub struct PlayOptions {
    /// Positions the search may look at for each move.
    pub nodes: u64,
    /// The game starts with a number of random moves in this range, both ends included, so that games differ and
    /// so that some start with one side already ahead. Without lopsided games the fit cannot learn what a piece
    /// is worth.
    pub open_min: u64,
    pub open_max: u64,
    /// A game still going after this many moves is a draw.
    pub max_plies: usize,
    pub weights: Weights,
}

pub struct Sample {
    pub state: State,
    /// What the search said about the position when it chose its move, from the side to move.
    pub score: i32,
    pub depth: u32,
}

pub struct PlayedGame {
    /// Every position the search moved from, in order. The random opening moves are not in it.
    pub samples: Vec<Sample>,
    pub outcome: Outcome,
    pub opening: usize,
}

/// One game of the engine against itself. `seed` and `index` fix it completely.
pub fn play_game(seed: u64, index: u64, o: &PlayOptions) -> PlayedGame {
    let mut rng = Rng::new(seed.wrapping_mul(0x9e3779b97f4a7c15) ^ index.wrapping_mul(0xd1b54a32d192ed03));
    // A game that ends inside its random opening has nothing to teach, so deal again.
    let (mut game, opening) = loop {
        let mut game = Game::new(random_deal(&mut rng));
        let opening = (o.open_min + rng.below(o.open_max - o.open_min + 1)) as usize;
        let mut list = MoveList::new();
        for _ in 0..opening {
            if game.over() {
                break;
            }
            gen_moves(game.state(), &mut list);
            game.play(list.moves[rng.below(list.len as u64) as usize]).expect("a generated move is legal");
        }
        if !game.over() {
            break (game, opening);
        }
    };
    let mut samples = Vec::new();
    while !game.over() && game.moves.len() < o.max_plies {
        let r = search_timed(&game.states, o.nodes, MAX_DEPTH, None, &o.weights, None);
        samples.push(Sample { state: *game.state(), score: r.score, depth: r.depth });
        game.play(r.best.expect("a position that is not over has a move")).expect("the search's move is legal");
    }
    PlayedGame { samples, outcome: game.outcome.unwrap_or(Outcome::Draw), opening }
}

/// What the side to move in `s` got out of a game that ended in `outcome`: 1 for a win, 0 for a loss, half for a draw.
pub fn label(s: &State, outcome: Outcome) -> f32 {
    match (outcome, s.turn) {
        (Outcome::Draw, _) => 0.5,
        (Outcome::Red, 0) | (Outcome::Blue, 1) => 1.0,
        _ => 0.0,
    }
}

/// The positions the fit works on, already turned into table slots (see `pst::features`).
pub struct Data {
    pub game: Vec<u64>,
    pub students: Vec<u8>,
    pub label: Vec<f32>,
    /// Row `i` owns `slot[start[i]..start[i + 1]]` and the same range of `count`.
    start: Vec<u32>,
    slot: Vec<u16>,
    count: Vec<i8>,
    scratch: Vec<(u16, i8)>,
}

impl Default for Data {
    fn default() -> Self {
        Data::new()
    }
}

impl Data {
    pub fn new() -> Data {
        Data { game: vec![], students: vec![], label: vec![], start: vec![0], slot: vec![], count: vec![], scratch: vec![] }
    }

    pub fn rows(&self) -> usize {
        self.label.len()
    }

    pub fn push(&mut self, game: u64, s: &State, label: f32) {
        let students = features(s, &mut self.scratch);
        for &(slot, count) in &self.scratch {
            self.slot.push(slot);
            self.count.push(count);
        }
        self.start.push(self.slot.len() as u32);
        self.game.push(game);
        self.students.push(students as u8);
        self.label.push(label);
    }

    /// The model's log-odds for row `i` (the same sum as `pst::model`).
    pub fn logit(&self, i: usize, theta: &[f64]) -> f64 {
        let (full, bare) = self.mix(i);
        let mut z = 0.0;
        for k in self.start[i] as usize..self.start[i + 1] as usize {
            let p = 2 * self.slot[k] as usize;
            z += self.count[k] as f64 * (theta[p] * full + theta[p + 1] * bare);
        }
        z
    }

    fn mix(&self, i: usize) -> (f64, f64) {
        let n = self.students[i] as f64;
        (n / FULL as f64, (FULL as f64 - n) / FULL as f64)
    }
}

/// The surprise at a result `y` when the model gave log-odds `z`. Written so that a large `z` cannot overflow.
fn log_loss(z: f64, y: f64) -> f64 {
    z.max(0.0) - y * z + (-z.abs()).exp().ln_1p()
}

fn logistic(z: f64) -> f64 {
    1.0 / (1.0 + (-z).exp())
}

pub struct FitOptions {
    pub iters: usize,
    /// The first step size. It falls in a straight line to a tenth of this by the last step.
    pub rate: f64,
    /// How hard the per-card extras are pulled toward zero. Without it they and the base table could trade the
    /// same points back and forth, and a card and square seen only a few times would get a wild number.
    pub l2_card: f64,
    /// Every `holdout`-th game is left out of the fit and used only to measure it. 0 leaves none out.
    pub holdout: u64,
    pub use_cards: bool,
    pub use_terms: bool,
    pub threads: usize,
}

impl Default for FitOptions {
    fn default() -> Self {
        FitOptions { iters: 400, rate: 0.03, l2_card: 1e-3, holdout: 10, use_cards: true, use_terms: true, threads: 1 }
    }
}

pub struct Fit {
    /// Two numbers per slot, full then bare, in log-odds.
    pub theta: Vec<f64>,
    /// Average log loss on the games fitted and on the games left out.
    pub train_loss: f64,
    pub held_loss: f64,
    pub train_rows: usize,
    pub held_rows: usize,
    /// The largest slope left at the end. Near zero means the fit has settled.
    pub slope: f64,
}

pub fn is_held(game: u64, holdout: u64) -> bool {
    holdout != 0 && game % holdout == 0
}

/// Rows per block of work. Fixed, so the sums come out the same whatever the number of threads.
const BLOCK: usize = 1 << 15;

/// Sum of the loss and of its slope over the fitted rows, block by block and added up in block order.
fn loss_and_slope(d: &Data, theta: &[f64], holdout: u64, threads: usize) -> (f64, Vec<f64>, usize) {
    let blocks = d.rows().div_ceil(BLOCK);
    let one = |b: usize| {
        let (mut loss, mut slope, mut rows) = (0.0, vec![0.0; theta.len()], 0usize);
        for i in b * BLOCK..((b + 1) * BLOCK).min(d.rows()) {
            if is_held(d.game[i], holdout) {
                continue;
            }
            let (z, y) = (d.logit(i, theta), d.label[i] as f64);
            loss += log_loss(z, y);
            rows += 1;
            let pull = logistic(z) - y;
            let (full, bare) = d.mix(i);
            for k in d.start[i] as usize..d.start[i + 1] as usize {
                let p = 2 * d.slot[k] as usize;
                let c = pull * d.count[k] as f64;
                slope[p] += c * full;
                slope[p + 1] += c * bare;
            }
        }
        (loss, slope, rows)
    };
    let threads = threads.clamp(1, blocks.max(1));
    let mut parts: Vec<Option<(f64, Vec<f64>, usize)>> = (0..blocks).map(|_| None).collect();
    std::thread::scope(|scope| {
        let handles: Vec<_> = (0..threads)
            .map(|t| scope.spawn(move || (t..blocks).step_by(threads).map(|b| (b, one(b))).collect::<Vec<_>>()))
            .collect();
        for h in handles {
            for (b, part) in h.join().expect("a fitting thread panicked") {
                parts[b] = Some(part);
            }
        }
    });
    let (mut loss, mut slope, mut rows) = (0.0, vec![0.0; theta.len()], 0usize);
    for part in parts {
        let (l, s, r) = part.expect("every block was worked");
        loss += l;
        rows += r;
        for (a, b) in slope.iter_mut().zip(&s) {
            *a += b;
        }
    }
    (loss, slope, rows)
}

/// Average log loss of `theta` on the rows left out (`held` true) or on the rows fitted.
pub fn average_loss(d: &Data, theta: &[f64], holdout: u64, held: bool) -> (f64, usize) {
    let (mut loss, mut rows) = (0.0, 0usize);
    for i in 0..d.rows() {
        if is_held(d.game[i], holdout) == held {
            loss += log_loss(d.logit(i, theta), d.label[i] as f64);
            rows += 1;
        }
    }
    (if rows == 0 { f64::NAN } else { loss / rows as f64 }, rows)
}

/// Fit the table. `log` gets a line every 25 steps.
pub fn fit(d: &Data, o: &FitOptions, log: &dyn Fn(&str)) -> Fit {
    let l = layout();
    let n = 2 * l.slots;
    // Slots that are switched off stay at zero because their slope is never applied.
    let is_term = |slot: usize| l.term[1..].contains(&(slot as u16));
    let live: Vec<bool> = (0..n).map(|p| (o.use_cards || !l.card[p / 2]) && (o.use_terms || !is_term(p / 2))).collect();
    let mut theta = vec![0.0; n];
    // Adam: each parameter's step is scaled by how large its recent slopes have been. Card slots are met far
    // less often than base slots, and this keeps them from lagging behind.
    let (mut m, mut v) = (vec![0.0; n], vec![0.0; n]);
    let (b1, b2, eps) = (0.9f64, 0.999f64, 1e-8f64);
    let mut slope_left = 0.0;
    for step in 1..=o.iters {
        let (loss, mut slope, rows) = loss_and_slope(d, &theta, o.holdout, o.threads);
        let mut penalty = 0.0;
        for p in 0..n {
            slope[p] /= rows.max(1) as f64;
            if l.card[p / 2] {
                slope[p] += 2.0 * o.l2_card * theta[p];
                penalty += o.l2_card * theta[p] * theta[p];
            }
            if !live[p] {
                slope[p] = 0.0;
            }
        }
        slope_left = slope.iter().fold(0.0f64, |a, s| a.max(s.abs()));
        if step % 25 == 0 || step == 1 || step == o.iters {
            log(&format!(
                "step {step} of {}: loss {:.6} on {rows} positions (with the pull on card numbers {:.6}), largest slope {slope_left:.2e}",
                o.iters,
                loss / rows.max(1) as f64,
                loss / rows.max(1) as f64 + penalty
            ));
        }
        let rate = o.rate * (1.0 - 0.9 * (step - 1) as f64 / o.iters.max(2) as f64);
        for p in 0..n {
            m[p] = b1 * m[p] + (1.0 - b1) * slope[p];
            v[p] = b2 * v[p] + (1.0 - b2) * slope[p] * slope[p];
            let (mh, vh) = (m[p] / (1.0 - b1.powi(step as i32)), v[p] / (1.0 - b2.powi(step as i32)));
            theta[p] -= rate * mh / (vh.sqrt() + eps);
        }
    }
    let (train_loss, train_rows) = average_loss(d, &theta, o.holdout, false);
    let (held_loss, held_rows) = average_loss(d, &theta, o.holdout, true);
    Fit { theta, train_loss, held_loss, train_rows, held_rows, slope: slope_left }
}

/// Points per unit of log-odds that make the average Student in the base table worth 100, the same unit the
/// hand-made evaluation used. Only a unit: it changes no move, because every number is multiplied alike.
pub fn points_per_logit(theta: &[f64]) -> Result<f64, String> {
    let l = layout();
    let mut sum = 0.0;
    for sq in 0..25 {
        let p = 2 * l.sq[0][0][sq] as usize;
        sum += theta[p] + theta[p + 1];
    }
    let mean = sum / 50.0;
    if mean <= 0.0 {
        return Err(format!("the fit says a Student is worth {mean:.3}, which cannot be right"));
    }
    Ok(100.0 / mean)
}

/// How well a fixed evaluation predicts results once its points are turned into log-odds at the best single rate.
/// `rows` picks the rows to fit that one rate on, and the loss is reported on those and on the rest. Returns
/// (points per unit of log-odds, loss on the picked rows, loss on the rest).
pub fn loss_of_scores(score: &[i32], label: &[f32], rows: &dyn Fn(usize) -> bool) -> (f64, f64, f64) {
    let average = |k: f64, picked: bool| {
        let (mut loss, mut n) = (0.0, 0usize);
        for i in 0..score.len() {
            if rows(i) == picked {
                loss += log_loss(k * score[i] as f64, label[i] as f64);
                n += 1;
            }
        }
        if n == 0 { f64::NAN } else { loss / n as f64 }
    };
    // The loss has one lowest point in the rate, so narrowing a bracket by the golden ratio finds it.
    let (mut lo, mut hi) = (1e-5f64, 0.2f64);
    let g = 0.618_033_988_75;
    let (mut a, mut b) = (hi - g * (hi - lo), lo + g * (hi - lo));
    let (mut fa, mut fb) = (average(a, true), average(b, true));
    for _ in 0..60 {
        if fa < fb {
            hi = b;
            b = a;
            fb = fa;
            a = hi - g * (hi - lo);
            fa = average(a, true);
        } else {
            lo = a;
            a = b;
            fa = fb;
            b = lo + g * (hi - lo);
            fb = average(b, true);
        }
    }
    let k = (lo + hi) / 2.0;
    (1.0 / k, average(k, true), average(k, false))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::pst::{model, Anchors, Pst};
    use crate::rules::apply;

    fn quick() -> PlayOptions {
        PlayOptions { nodes: 300, open_min: 2, open_max: 6, max_plies: 120, weights: Weights::PLAYING }
    }

    #[test]
    fn the_same_seed_and_index_give_the_same_game_and_another_index_another() {
        let (a, b, c) = (play_game(7, 3, &quick()), play_game(7, 3, &quick()), play_game(7, 4, &quick()));
        let states = |g: &PlayedGame| g.samples.iter().map(|s| (s.state, s.score)).collect::<Vec<_>>();
        assert_eq!(states(&a), states(&b));
        assert_eq!(a.outcome, b.outcome);
        assert_ne!(states(&a), states(&c));
    }

    #[test]
    fn a_game_is_a_real_game_and_its_positions_carry_its_result() {
        let mut outcomes = [0usize; 3];
        for index in 0..40 {
            let g = play_game(11, index, &quick());
            assert!((2..=6).contains(&g.opening));
            assert!(!g.samples.is_empty());
            // Each kept position follows from the one before by two legal moves at most one ply apart: here, exactly
            // one move, because every position after the opening is kept.
            for pair in g.samples.windows(2) {
                let mut list = MoveList::new();
                gen_moves(&pair[0].state, &mut list);
                assert!(list.as_slice().iter().any(|&m| apply(&pair[0].state, m).0 == pair[1].state));
            }
            let last = g.samples.last().unwrap().state;
            match g.outcome {
                Outcome::Draw => outcomes[2] += 1,
                // A decided game ends with the winner to move: the last kept position is the one it won from.
                won => {
                    assert_eq!(label(&last, won), 1.0, "the side that moved last is the side that won");
                    outcomes[(won == Outcome::Blue) as usize] += 1;
                }
            }
            for s in &g.samples {
                let mine = label(&s.state, g.outcome);
                let theirs = label(&crate::table::swap(&s.state), g.outcome);
                assert_eq!(mine + theirs, 1.0);
            }
        }
        assert!(outcomes[0] > 5 && outcomes[1] > 5, "both colours should win some of 40 games: {outcomes:?}");
    }

    #[test]
    fn a_label_is_the_result_for_the_side_to_move() {
        let red_to_move = random_deal(&mut Rng::new(1));
        let red_to_move = State { turn: 0, ..red_to_move };
        let blue_to_move = State { turn: 1, ..red_to_move };
        assert_eq!(label(&red_to_move, Outcome::Red), 1.0);
        assert_eq!(label(&red_to_move, Outcome::Blue), 0.0);
        assert_eq!(label(&blue_to_move, Outcome::Blue), 1.0);
        assert_eq!(label(&blue_to_move, Outcome::Red), 0.0);
        assert_eq!(label(&blue_to_move, Outcome::Draw), 0.5);
    }

    /// Positions from random play, each labelled by a coin weighted with the chance a known table gives it.
    fn made_up(truth: &[f64], rows: usize, seed: u64) -> Data {
        let mut rng = Rng::new(seed);
        let mut d = Data::new();
        let mut feats = Vec::new();
        let mut game = 0;
        while d.rows() < rows {
            let mut s = random_deal(&mut rng);
            game += 1;
            for _ in 0..40 {
                let n = features(&s, &mut feats);
                let chance = logistic(model(truth, n, &feats));
                d.push(game, &s, if rng.unit() < chance { 1.0 } else { 0.0 });
                let mut list = MoveList::new();
                gen_moves(&s, &mut list);
                let (next, winner) = apply(&s, list.moves[rng.below(list.len as u64) as usize]);
                if winner.is_some() {
                    break;
                }
                s = next;
            }
        }
        d
    }

    /// A table with a clear shape: Students worth 1, more toward the far side, and the Master worth more in the middle.
    fn known_table() -> Vec<f64> {
        let l = layout();
        let mut theta = vec![0.0; 2 * l.slots];
        for sq in 0..25 {
            let (file, rank) = ((sq % 5) as f64, (sq / 5) as f64);
            theta[2 * l.sq[0][0][sq] as usize] = 1.0 + 0.15 * rank;
            theta[2 * l.sq[0][0][sq] as usize + 1] = 0.6 + 0.3 * rank;
            theta[2 * l.sq[0][1][sq] as usize] = 0.5 - 0.2 * (file - 2.0).abs();
        }
        theta[2 * l.term[0] as usize] = 0.3;
        theta[2 * l.term[2] as usize] = 0.05;
        theta
    }

    #[test]
    fn the_fit_finds_a_table_that_was_used_to_make_the_results() {
        let truth = known_table();
        let d = made_up(&truth, 60_000, 21);
        let o = FitOptions { iters: 300, use_cards: false, ..FitOptions::default() };
        let f = fit(&d, &o, &|_| {});
        // The table that made the results is the best any table can do on fresh rows, give or take chance. The fit
        // must come close to it on the games it never saw, and far closer than knowing nothing (a loss of ln 2).
        let (best, rows) = average_loss(&d, &truth, o.holdout, true);
        assert!(rows > 4000 && f.held_rows == rows);
        assert!(f.held_loss < best + 0.004, "left-out loss {} against the true table's {best}", f.held_loss);
        assert!(best < 0.62 && f.held_loss < 0.62);
        // And it values positions as the true table does, not just equally well on average: on the left-out rows the
        // two differ by a small part of the 1.0 that a Student is worth. (Single numbers of the table are a poor
        // check, because a square that random play rarely reaches is fitted from a handful of rows.)
        let held: Vec<usize> = (0..d.rows()).filter(|&i| is_held(d.game[i], o.holdout)).collect();
        let apart = held.iter().map(|&i| (d.logit(i, &f.theta) - d.logit(i, &truth)).abs()).sum::<f64>() / held.len() as f64;
        let spread = held.iter().map(|&i| d.logit(i, &truth).abs()).sum::<f64>() / held.len() as f64;
        assert!(apart < 0.15 && spread > 0.5, "fit and truth differ by {apart} on positions that spread over {spread}");
        assert!(f.slope < 1e-3, "the fit should have settled: {}", f.slope);
        // Card numbers were switched off, so they are exactly zero.
        let l = layout();
        assert!((0..2 * l.slots).filter(|p| l.card[p / 2]).all(|p| f.theta[p] == 0.0));
    }

    #[test]
    fn the_fit_is_the_same_with_one_thread_or_four() {
        let d = made_up(&known_table(), 80_000, 22);
        let one = fit(&d, &FitOptions { iters: 20, threads: 1, ..FitOptions::default() }, &|_| {});
        let four = fit(&d, &FitOptions { iters: 20, threads: 4, ..FitOptions::default() }, &|_| {});
        assert!(d.rows() > 2 * BLOCK, "the test needs more than one block of rows");
        assert_eq!(one.theta, four.theta);
    }

    #[test]
    fn the_games_left_out_have_no_say_in_the_fit() {
        // If they did, the loss measured on them would flatter the table. So turn every left-out result upside
        // down and fit again: the table must not move at all, and its loss on those games must get worse.
        let mut d = made_up(&known_table(), 30_000, 24);
        let o = FitOptions { iters: 40, holdout: 4, ..FitOptions::default() };
        let before = fit(&d, &o, &|_| {});
        let mut turned = 0;
        for i in 0..d.rows() {
            if is_held(d.game[i], o.holdout) {
                d.label[i] = 1.0 - d.label[i];
                turned += 1;
            }
        }
        let after = fit(&d, &o, &|_| {});
        assert!(turned > 5000 && turned == before.held_rows && before.train_rows + turned == d.rows());
        assert_eq!(before.theta, after.theta);
        assert_eq!(before.train_loss, after.train_loss);
        assert!(after.held_loss > before.held_loss + 0.1, "{} then {}", before.held_loss, after.held_loss);
    }

    #[test]
    fn the_pull_on_card_numbers_keeps_them_small() {
        let d = made_up(&known_table(), 40_000, 23);
        let size = |l2: f64| {
            let f = fit(&d, &FitOptions { iters: 150, l2_card: l2, ..FitOptions::default() }, &|_| {});
            let l = layout();
            (0..2 * l.slots).filter(|p| l.card[p / 2]).map(|p| f.theta[p].abs()).sum::<f64>()
        };
        let (loose, tight) = (size(1e-5), size(1e-1));
        assert!(loose > 0.0 && tight < loose / 4.0, "loose {loose}, tight {tight}");
    }

    #[test]
    fn a_fitted_table_becomes_points_with_the_average_student_at_100() {
        let truth = known_table();
        let scale = points_per_logit(&truth).unwrap();
        let a = Anchors::from_params(&truth, scale);
        let mean: f64 = (0..2).flat_map(|anchor| (0..25).map(move |sq| (anchor, sq))).map(|(anchor, sq)| a.get(anchor, 0, 0, sq) as f64).sum::<f64>() / 50.0;
        assert!((mean - 100.0).abs() < 1.0, "{mean}");
        assert!(Pst::new(&a).is_ok());
        assert!(points_per_logit(&vec![0.0; truth.len()]).is_err());
    }

    #[test]
    fn a_fixed_evaluation_is_measured_at_its_best_rate() {
        // Scores that are exactly 50 points per unit of log-odds, with results drawn from those odds.
        let mut rng = Rng::new(31);
        let (mut score, mut y) = (Vec::new(), Vec::new());
        for _ in 0..40_000 {
            let z = rng.unit() * 6.0 - 3.0;
            score.push((z * 50.0).round() as i32);
            y.push(if rng.unit() < logistic(z) { 1.0f32 } else { 0.0 });
        }
        let (points, fitted, rest) = loss_of_scores(&score, &y, &|i| i % 4 != 0);
        assert!((points - 50.0).abs() < 3.0, "{points}");
        assert!((fitted - rest).abs() < 0.02 && fitted < 0.55, "{fitted} {rest}");
    }
}
