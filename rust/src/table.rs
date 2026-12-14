//! Exact endgame tables for one deal of five cards.
//!
//! A table holds every position in which each side has at most `k` pieces
//! (Master included), solved as a win, a loss or a draw for the side to move,
//! with the number of plies to the end. It is built by retrograde analysis:
//! start from the positions that win at once, then work backwards one ply at
//! a time, so a position is labelled a win at the first ply a losing reply is
//! found and a loss at the ply its last escape turns out to lose. Anything
//! never labelled is a draw, because neither side can force the end.
//!
//! **Symmetry.** Only positions with red to move are stored. A position with
//! blue to move is the same position with the board turned half way round and
//! the colours, hands and Masters swapped (the card offsets are read from each
//! owner's seat, so the rules are the same for both). This halves the table,
//! and it is also why the work is one big graph: a non-capturing move changes
//! the side to move, so it lands in the swapped slice.
//!
//! **Why it can be trusted.** `Table::verify` re-derives every entry from its
//! forward moves, using only the ordinary move generator and the table itself,
//! and does not share the backward-move code that built it. A table that
//! passes is a fixed point of the rules whose wins and losses all have a
//! strictly decreasing distance, which makes it exact, draws included.

use crate::cards_data::N_CARDS;
use crate::rules::{apply, gen_moves, tables, Move, MoveList, State, ARCH, BLUE, RED};
use std::sync::atomic::{AtomicU64, AtomicU8, AtomicUsize, Ordering};
use std::time::Instant;

/// `C[n][r]` for n up to 25 and r up to 3.
const fn binomials() -> [[u32; 4]; 26] {
    let mut t = [[0u32; 4]; 26];
    let mut n = 0;
    while n < 26 {
        t[n][0] = 1;
        let mut r = 1;
        while r < 4 {
            t[n][r] = if n == 0 { 0 } else { t[n - 1][r - 1] + t[n - 1][r] };
            r += 1;
        }
        n += 1;
    }
    t
}
static C: [[u32; 4]; 26] = binomials();

/// Boards with `a` red and `b` blue pieces, one Master each: the red set, which of its
/// pieces is the Master, then the blue set among the free squares and its Master.
pub fn boards(a: usize, b: usize) -> u64 {
    C[25][a] as u64 * a as u64 * C[25 - a][b] as u64 * b as u64
}

fn rev25(bb: u32) -> u32 {
    bb.reverse_bits() >> 7
}

/// The same position seen from the other side of the table. An involution.
pub fn swap(s: &State) -> State {
    State {
        bb: [rev25(s.bb[1]), rev25(s.bb[0])],
        master: [24 - s.master[1], 24 - s.master[0]],
        hands: [s.hands[1], s.hands[0]],
        spare: s.spare,
        turn: 1 - s.turn,
    }
}

/// With red to move the position is already the one stored; otherwise swap it.
pub fn canonical(s: &State) -> State {
    if s.turn == RED { *s } else { swap(s) }
}

/// A position in which a Master already stands on the enemy arch is a finished game, not a position.
fn is_live(red_to_move: &State) -> bool {
    red_to_move.master[0] != ARCH[1] && red_to_move.master[1] != ARCH[0]
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Value {
    /// The side to move wins in this many plies.
    Win(u8),
    /// The side to move loses in this many plies, whatever it plays.
    Loss(u8),
    Draw,
}

fn decode(v: u8) -> Value {
    match v {
        0 => Value::Draw,
        v if v & 1 == 1 => Value::Win(v),
        v => Value::Loss(v),
    }
}

/// How the five cards of a deal are arranged: two for red, two for blue and the spare, 30 ways.
struct Arrangements {
    ids: [u8; 5],
    /// position in `ids` of each card id, or 255
    pos: [u8; N_CARDS],
    /// index of the pair (r0, r1), r0 < r1, among the ten pairs
    pair: [[u8; 5]; 5],
    /// arrangement number -> (red hand, blue hand, spare), hands in ascending id order
    unarr: [([u8; 2], [u8; 2], u8); 30],
}

impl Arrangements {
    fn new(deal: [u8; 5]) -> Arrangements {
        let mut ids = deal;
        ids.sort_unstable();
        assert!(ids.windows(2).all(|w| w[0] != w[1]), "a deal has five different cards");
        let mut pos = [255u8; N_CARDS];
        for (i, &c) in ids.iter().enumerate() {
            pos[c as usize] = i as u8;
        }
        let mut pair = [[0u8; 5]; 5];
        let mut unarr = [([0u8; 2], [0u8; 2], 0u8); 30];
        let mut p = 0usize;
        for r0 in 0..5 {
            for r1 in r0 + 1..5 {
                pair[r0][r1] = p as u8;
                let rem: Vec<usize> = (0..5).filter(|&i| i != r0 && i != r1).collect();
                for (si, &sp) in rem.iter().enumerate() {
                    let blue: Vec<usize> = rem.iter().copied().filter(|&i| i != sp).collect();
                    unarr[p * 3 + si] = ([ids[r0], ids[r1]], [ids[blue[0]], ids[blue[1]]], ids[sp]);
                }
                p += 1;
            }
        }
        Arrangements { ids, pos, pair, unarr }
    }

    fn index(&self, s: &State) -> usize {
        let (r0, r1) = (self.pos[s.hands[0][0] as usize] as usize, self.pos[s.hands[0][1] as usize] as usize);
        let sp = self.pos[s.spare as usize] as usize;
        let si = (0..sp).filter(|&i| i != r0 && i != r1).count();
        self.pair[r0][r1] as usize * 3 + si
    }
}

#[derive(Clone, Copy, Debug)]
pub struct SliceInfo {
    pub a: usize,
    pub b: usize,
    pub offset: u64,
    pub states: u64,
}

pub struct Table {
    pub k: usize,
    /// Only slices with a + b at most this are stored. 2k means every slice up to k a side.
    pub max_total: usize,
    pub deal: [u8; 5],
    arr: Arrangements,
    pub slices: Vec<SliceInfo>,
    slice_at: [[usize; 4]; 4],
    pub values: Vec<u8>,
}

#[derive(Clone, Debug)]
pub struct SliceStats {
    pub a: usize,
    pub b: usize,
    pub live: u64,
    pub wins: u64,
    pub losses: u64,
    pub draws: u64,
}

#[derive(Clone, Debug)]
pub struct BuildStats {
    pub states: u64,
    pub init_secs: f64,
    pub levels_secs: f64,
    pub levels: u32,
    pub max_depth: u32,
    pub slices: Vec<SliceStats>,
}

#[derive(Clone, Debug)]
pub struct VerifyReport {
    pub checked: u64,
    pub mismatches: u64,
    pub first: Vec<String>,
    pub secs: f64,
}

fn tz(x: u32) -> u8 {
    x.trailing_zeros() as u8
}

fn as_atomic(v: &mut [u8]) -> &[AtomicU8] {
    // SAFETY: AtomicU8 has the same size and alignment as u8, and the exclusive borrow of `v`
    // lasts as long as the returned reference, so nothing else can touch the bytes meanwhile.
    unsafe { std::slice::from_raw_parts(v.as_mut_ptr() as *const AtomicU8, v.len()) }
}

/// Run `work` on `threads` threads. Each is handed the same shared counter to claim chunks with.
fn run_workers<T: Send>(threads: usize, work: impl Fn(&AtomicUsize) -> T + Sync) -> Vec<T> {
    let next = AtomicUsize::new(0);
    std::thread::scope(|sc| {
        let handles: Vec<_> = (0..threads.max(1)).map(|_| sc.spawn(|| work(&next))).collect();
        handles.into_iter().map(|h| h.join().expect("worker thread panicked")).collect()
    })
}

impl Table {
    pub fn layout(deal: [u8; 5], k: usize) -> Table {
        Table::layout_capped(deal, k, 2 * k)
    }

    /// Every slice with at most `k` pieces a side and at most `max_total` pieces in all.
    ///
    /// Leaving out the biggest slices stays exact as long as what is left is closed under moves. A quiet move
    /// keeps the piece counts (and the swap only exchanges the two sides), and a capture only takes a piece away,
    /// so every move from a slice lands in that slice or one with fewer pieces. A cap on a + b is symmetric
    /// and downward closed, so no stored position ever needs one that was left out.
    pub fn layout_capped(deal: [u8; 5], k: usize, max_total: usize) -> Table {
        assert!((1..=3).contains(&k), "k is 1, 2 or 3");
        assert!((2..=2 * k).contains(&max_total), "max_total is from 2 up to 2k");
        let mut slices = Vec::new();
        let mut slice_at = [[usize::MAX; 4]; 4];
        let mut offset = 0u64;
        for a in 1..=k {
            for b in 1..=k {
                if a + b > max_total {
                    continue;
                }
                let states = boards(a, b) * 30;
                slice_at[a][b] = slices.len();
                slices.push(SliceInfo { a, b, offset, states });
                offset += states;
            }
        }
        let arr = Arrangements::new(deal);
        Table { k, max_total, deal: arr.ids, arr, slices, slice_at, values: Vec::new() }
    }

    pub fn total_states(&self) -> u64 {
        self.slices.iter().map(|s| s.states).sum()
    }

    /// Where a position with red to move is stored, or None if it is outside the table.
    pub fn index(&self, x: &State) -> Option<u64> {
        debug_assert_eq!(x.turn, RED);
        let (a, b) = (x.bb[0].count_ones() as usize, x.bb[1].count_ones() as usize);
        if a == 0 || b == 0 || a > self.k || b > self.k || self.slice_at[a][b] == usize::MAX {
            return None;
        }
        if self.arr.pos[x.spare as usize] == 255 || x.hands.iter().flatten().any(|&c| self.arr.pos[c as usize] == 255) {
            return None;
        }
        let (mut rank_r, mut m_r, mut i) = (0u32, 0usize, 0usize);
        let mut bits = x.bb[0];
        while bits != 0 {
            let p = tz(bits);
            bits &= bits - 1;
            i += 1;
            rank_r += C[p as usize][i];
            if p < x.master[0] {
                m_r += 1;
            }
        }
        let (mut rank_b, mut m_b, mut j) = (0u32, 0usize, 0usize);
        let mut bits = x.bb[1];
        while bits != 0 {
            let p = tz(bits);
            bits &= bits - 1;
            j += 1;
            let q = p as u32 - (x.bb[0] & ((1u32 << p) - 1)).count_ones();
            rank_b += C[q as usize][j];
            if p < x.master[1] {
                m_b += 1;
            }
        }
        let board = ((rank_r as u64 * a as u64 + m_r as u64) * C[25 - a][b] as u64 + rank_b as u64) * b as u64 + m_b as u64;
        let s = &self.slices[self.slice_at[a][b]];
        Some(s.offset + board * 30 + self.arr.index(x) as u64)
    }

    pub fn unindex(&self, idx: u64) -> State {
        let si = self.slices.iter().rposition(|s| s.offset <= idx).expect("index inside the table");
        let s = &self.slices[si];
        let rel = idx - s.offset;
        let (hr, hb, spare) = self.arr.unarr[(rel % 30) as usize];
        let mut board = rel / 30;
        let (a, b) = (s.a, s.b);
        let m_b = (board % b as u64) as usize;
        board /= b as u64;
        let cb = C[25 - a][b] as u64;
        let rank_b = (board % cb) as u32;
        board /= cb;
        let m_r = (board % a as u64) as usize;
        let rank_r = (board / a as u64) as u32;
        let red = unrank(rank_r, a);
        let mut bb0 = 0u32;
        for &p in &red[..a] {
            bb0 |= 1 << p;
        }
        let blue_q = unrank(rank_b, b);
        let mut bb1 = 0u32;
        let mut blue_pos = [0u8; 3];
        for (n, &q) in blue_q[..b].iter().enumerate() {
            // Put back the squares the red pieces occupy: the q-th free square.
            let mut p = q;
            for &r in &red[..a] {
                if r <= p {
                    p += 1;
                }
            }
            bb1 |= 1 << p;
            blue_pos[n] = p;
        }
        State { bb: [bb0, bb1], master: [red[m_r], blue_pos[m_b]], hands: [hr, hb], spare, turn: RED }
    }

    pub fn probe(&self, s: &State) -> Option<Value> {
        // Most positions in a search are far too big for the table, so turn them away before any work.
        if s.bb[0].count_ones() as usize > self.k || s.bb[1].count_ones() as usize > self.k {
            return None;
        }
        let x = canonical(s);
        if !is_live(&x) {
            return None;
        }
        self.index(&x).map(|i| decode(self.values[i as usize]))
    }

    /// The canonical position reached by `m` from the red-to-move position `x`, or None if `m` wins.
    fn successor(&self, x: &State, m: Move) -> Option<u64> {
        let (n, winner) = apply(x, m);
        if winner.is_some() {
            return None;
        }
        Some(self.index(&swap(&n)).expect("a move never leaves the table"))
    }

    /// Positions (canonical, red to move) from which one ordinary move leads to `y`.
    fn predecessors(&self, y: &State, out: &mut Vec<State>) {
        out.clear();
        let t = tables();
        let c = y.spare;
        let occupied = y.bb[0] | y.bb[1];
        // Putting back a captured red Student gives a slice with one more red piece, which must be stored.
        let a = y.bb[0].count_ones() as usize;
        let b = y.bb[1].count_ones() as usize;
        let can_restore = a < self.k && self.slice_at[a + 1][b] != usize::MAX;
        for xi in 0..2 {
            // Blue played `c`, then took the old spare `x` into its hand.
            let x = y.hands[1][xi];
            let other = y.hands[1][1 - xi];
            let blue_before = if c < other { [c, other] } else { [other, c] };
            let mut pawns = y.bb[1];
            while pawns != 0 {
                let to = tz(pawns);
                pawns &= pawns - 1;
                let mut froms = t.src[c as usize][BLUE as usize][to as usize] & !occupied;
                while froms != 0 {
                    let from = tz(froms);
                    froms &= froms - 1;
                    let mut z = *y;
                    z.bb[1] = (y.bb[1] & !(1 << to)) | (1 << from);
                    if y.master[1] == to {
                        if from == ARCH[0] {
                            continue; // blue's Master would already have won on the red arch
                        }
                        z.master[1] = from;
                    }
                    z.hands[1] = blue_before;
                    z.spare = x;
                    z.turn = BLUE;
                    out.push(swap(&z));
                    if can_restore {
                        // The move may have captured a red Student, which stood where blue's pawn is now.
                        let mut z2 = z;
                        z2.bb[0] |= 1 << to;
                        out.push(swap(&z2));
                    }
                }
            }
            // A pass: same board, but only if blue had no other move to make.
            let mut z = *y;
            z.hands[1] = blue_before;
            z.spare = x;
            z.turn = BLUE;
            let mut list = MoveList::new();
            gen_moves(&z, &mut list);
            if list.len > 0 && list.moves[0].is_pass() {
                out.push(swap(&z));
            }
        }
    }

    /// Build the table for `deal`, with every position that has at most `k` pieces a side.
    /// `log` receives progress lines; the result is exact and independent of `threads`.
    ///
    /// Memory is one byte per state and nothing else: each ply is found by scanning the whole array for
    /// the value it is working on, and a position is only called lost after its moves are looked at again.
    pub fn build(deal: [u8; 5], k: usize, threads: usize, log: &(dyn Fn(&str) + Sync)) -> (Table, BuildStats) {
        Table::build_capped(deal, k, 2 * k, threads, log)
    }

    /// Like `build`, with only the slices that have at most `max_total` pieces in all (see `layout_capped`).
    pub fn build_capped(deal: [u8; 5], k: usize, max_total: usize, threads: usize, log: &(dyn Fn(&str) + Sync)) -> (Table, BuildStats) {
        let mut table = Table::layout_capped(deal, k, max_total);
        let n = table.total_states();
        assert!(n < u32::MAX as u64, "indices must fit in 32 bits");
        let n = n as usize;
        let mut values = vec![0u8; n];
        let t0 = Instant::now();
        let mut live_counts = vec![0u64; table.slices.len()];
        const CHUNK: usize = 1 << 16;
        let vals = as_atomic(&mut values);

        // Phase 1: positions with a move that wins at once get value 1.
        let done = AtomicU64::new(0);
        let per_thread = run_workers(threads, |next| {
            let mut live = vec![0u64; table.slices.len()];
            let mut list = MoveList::new();
            let mut at_once = 0u64;
            loop {
                let start = next.fetch_add(CHUNK, Ordering::Relaxed);
                if start >= n {
                    break;
                }
                for idx in start..(start + CHUNK).min(n) {
                    let x = table.unindex(idx as u64);
                    if !is_live(&x) {
                        continue;
                    }
                    live[table.slices.iter().rposition(|s| s.offset <= idx as u64).unwrap()] += 1;
                    gen_moves(&x, &mut list);
                    if list.as_slice().iter().any(|&m| apply(&x, m).1.is_some()) {
                        vals[idx].store(1, Ordering::Relaxed);
                        at_once += 1;
                    }
                }
                let d = done.fetch_add(CHUNK as u64, Ordering::Relaxed) + CHUNK as u64;
                if (d / CHUNK as u64) % 2048 == 0 {
                    let el = t0.elapsed().as_secs_f64();
                    let frac = (d as f64 / n as f64).min(1.0);
                    log(&format!(
                        "PROGRESS: setup {} of {} positions ({:.0}%), elapsed {:.0}s, ETA {:.0}s",
                        d.min(n as u64), n, frac * 100.0, el, el / frac - el
                    ));
                }
            }
            (at_once, live)
        });
        let mut at_once = 0u64;
        for (a, live) in per_thread {
            at_once += a;
            for (i, l) in live.iter().enumerate() {
                live_counts[i] += l;
            }
        }
        let init_secs = t0.elapsed().as_secs_f64();
        log(&format!("setup done in {:.1}s: {} positions win at once", init_secs, at_once));

        // Phase 2: one ply at a time. Level d holds the positions whose value is d.
        let t1 = Instant::now();
        let mut depth = 1u32;
        let mut assigned = at_once;
        let mut max_depth = 1u32;
        let mut produced = at_once;
        while produced > 0 {
            assert!(depth + 1 <= 255, "a distance beyond 254 plies does not fit in a byte");
            let win_level = depth % 2 == 1; // the positions in this level are won for their side to move
            let level_value = depth as u8;
            let new_value = (depth + 1) as u8;
            let counts = run_workers(threads, |next| {
                let mut made = 0u64;
                let mut preds = Vec::with_capacity(64);
                let mut list = MoveList::new();
                loop {
                    let start = next.fetch_add(CHUNK, Ordering::Relaxed);
                    if start >= n {
                        break;
                    }
                    for idx in start..(start + CHUNK).min(n) {
                        if vals[idx].load(Ordering::Relaxed) != level_value {
                            continue;
                        }
                        let y = table.unindex(idx as u64);
                        table.predecessors(&y, &mut preds);
                        for px in preds.iter() {
                            if !is_live(px) {
                                continue;
                            }
                            let pi = table.index(px).expect("a predecessor is inside the table") as usize;
                            if vals[pi].load(Ordering::Relaxed) != 0 {
                                continue;
                            }
                            if win_level {
                                // They can reach a position the opponent wins. They lose only if every move does.
                                gen_moves(px, &mut list);
                                let all_lose = list.as_slice().iter().all(|&m| {
                                    let (nx, w) = apply(px, m);
                                    w.is_none() && {
                                        let v = vals[table.index(&swap(&nx)).expect("a move never leaves the table") as usize]
                                            .load(Ordering::Relaxed);
                                        v & 1 == 1
                                    }
                                });
                                if all_lose
                                    && vals[pi].compare_exchange(0, new_value, Ordering::Relaxed, Ordering::Relaxed).is_ok()
                                {
                                    made += 1;
                                }
                            } else if vals[pi].compare_exchange(0, new_value, Ordering::Relaxed, Ordering::Relaxed).is_ok() {
                                // They can reach a position the opponent loses, so this one is a win.
                                made += 1;
                            }
                        }
                    }
                }
                made
            });
            produced = counts.iter().sum();
            depth += 1;
            if produced > 0 {
                max_depth = depth;
            }
            assigned += produced;
            log(&format!(
                "PROGRESS: ply {} done, {} new positions, {} labelled so far, elapsed {:.0}s (the number of plies is not known in advance, so no ETA)",
                depth - 1, produced, assigned, t0.elapsed().as_secs_f64()
            ));
        }
        let levels_secs = t1.elapsed().as_secs_f64();
        let mut slices = Vec::new();
        for (i, s) in table.slices.iter().enumerate() {
            let (mut w, mut l) = (0u64, 0u64);
            for idx in s.offset..s.offset + s.states {
                match vals[idx as usize].load(Ordering::Relaxed) {
                    0 => {}
                    v if v & 1 == 1 => w += 1,
                    _ => l += 1,
                }
            }
            slices.push(SliceStats { a: s.a, b: s.b, live: live_counts[i], wins: w, losses: l, draws: live_counts[i] - w - l });
        }
        let stats = BuildStats { states: n as u64, init_secs, levels_secs, levels: depth - 1, max_depth, slices };
        table.values = values;
        (table, stats)
    }

    /// Re-derive every entry from its forward moves and compare. See the module notes for why this proves the table.
    pub fn verify(&self, threads: usize, log: &(dyn Fn(&str) + Sync)) -> VerifyReport {
        let n = self.values.len();
        let t0 = Instant::now();
        let done = AtomicU64::new(0);
        const CHUNK: usize = 1 << 16;
        let results = run_workers(threads, |next| {
            let (mut checked, mut bad) = (0u64, 0u64);
            let mut first = Vec::new();
            let mut list = MoveList::new();
            loop {
                let start = next.fetch_add(CHUNK, Ordering::Relaxed);
                if start >= n {
                    break;
                }
                for idx in start..(start + CHUNK).min(n) {
                    let x = self.unindex(idx as u64);
                    if !is_live(&x) {
                        continue;
                    }
                    checked += 1;
                    gen_moves(&x, &mut list);
                    let (mut win_now, mut min_loss, mut max_win, mut any_draw) = (false, 255u32, 0u32, false);
                    for &m in list.as_slice() {
                        match self.successor(&x, m) {
                            None => win_now = true,
                            Some(s) => match self.values[s as usize] {
                                0 => any_draw = true,
                                v if v & 1 == 0 => min_loss = min_loss.min(v as u32),
                                v => max_win = max_win.max(v as u32),
                            },
                        }
                    }
                    let expected = if win_now {
                        1
                    } else if min_loss < 255 {
                        min_loss + 1
                    } else if any_draw {
                        0
                    } else {
                        max_win + 1
                    };
                    if expected != self.values[idx] as u32 {
                        bad += 1;
                        if first.len() < 5 {
                            first.push(format!("index {idx}: table says {}, its moves say {expected}", self.values[idx]));
                        }
                    }
                }
                let d = done.fetch_add(CHUNK as u64, Ordering::Relaxed) + CHUNK as u64;
                if (d / CHUNK as u64) % 2048 == 0 {
                    let el = t0.elapsed().as_secs_f64();
                    let frac = (d as f64 / n as f64).min(1.0);
                    log(&format!("PROGRESS: checked {} of {} positions ({:.0}%), elapsed {:.0}s, ETA {:.0}s", d.min(n as u64), n, frac * 100.0, el, el / frac - el));
                }
            }
            (checked, bad, first)
        });
        let mut report = VerifyReport { checked: 0, mismatches: 0, first: Vec::new(), secs: 0.0 };
        for (c, b, f) in results {
            report.checked += c;
            report.mismatches += b;
            report.first.extend(f);
        }
        report.first.truncate(5);
        report.secs = t0.elapsed().as_secs_f64();
        report
    }

    /// Check every position stored here against a bigger table of the same deal, using `probe` on the
    /// bigger one. Returns (positions checked, positions that differ, the first few differences).
    pub fn compare_with(&self, big: &Table) -> (u64, u64, Vec<String>) {
        assert_eq!(self.deal, big.deal, "the tables are for different deals");
        let (mut checked, mut bad, mut first) = (0u64, 0u64, Vec::new());
        for idx in 0..self.values.len() {
            let x = self.unindex(idx as u64);
            if !is_live(&x) {
                continue;
            }
            checked += 1;
            if decode(self.values[idx]) != big.probe(&x).expect("the bigger table covers every position of this one") {
                bad += 1;
                if first.len() < 5 {
                    first.push(format!("index {idx}"));
                }
            }
        }
        (checked, bad, first)
    }

    /// A one-line fingerprint of the cards in this deal, so a saved table is not used with changed cards.
    fn card_fingerprint(deal: &[u8; 5]) -> u64 {
        let mut h = 0xcbf29ce484222325u64;
        for &c in deal {
            for &(f, r) in crate::cards_data::MOVES[c as usize] {
                for byte in [c, f as u8, r as u8] {
                    h = (h ^ byte as u64).wrapping_mul(0x100000001b3);
                }
            }
        }
        h
    }

    pub fn save(&self, path: &std::path::Path) -> std::io::Result<()> {
        use std::io::Write;
        let mut f = std::io::BufWriter::new(std::fs::File::create(path)?);
        // ONITBL02 adds the piece-total cap; ONITBL01 files (no cap) still load.
        f.write_all(b"ONITBL02")?;
        f.write_all(&[self.k as u8, self.max_total as u8])?;
        f.write_all(&self.deal)?;
        f.write_all(&Self::card_fingerprint(&self.deal).to_le_bytes())?;
        f.write_all(&(self.values.len() as u64).to_le_bytes())?;
        f.write_all(&self.values)?;
        f.flush()
    }

    pub fn load(path: &std::path::Path) -> std::io::Result<Table> {
        use std::io::Read;
        let bad = |m: &str| std::io::Error::new(std::io::ErrorKind::InvalidData, m.to_string());
        let mut f = std::io::BufReader::new(std::fs::File::open(path)?);
        let mut magic = [0u8; 8];
        f.read_exact(&mut magic)?;
        let v2 = match &magic {
            b"ONITBL01" => false,
            b"ONITBL02" => true,
            _ => return Err(bad("not an Onitama table file")),
        };
        let mut head = [0u8; 1 + 1 + 5 + 8 + 8];
        f.read_exact(&mut head[..if v2 { 23 } else { 22 }])?;
        let (k, max_total, rest) = if v2 { (head[0] as usize, head[1] as usize, &head[2..]) } else { (head[0] as usize, 2 * head[0] as usize, &head[1..]) };
        let deal: [u8; 5] = rest[0..5].try_into().unwrap();
        if !(1..=3).contains(&k) || !(2..=2 * k).contains(&max_total) || deal.iter().any(|&c| c as usize >= N_CARDS) {
            return Err(bad("corrupt header"));
        }
        if u64::from_le_bytes(rest[5..13].try_into().unwrap()) != Self::card_fingerprint(&deal) {
            return Err(bad("the cards have changed since this table was built"));
        }
        let len = u64::from_le_bytes(rest[13..21].try_into().unwrap()) as usize;
        let mut t = Table::layout_capped(deal, k, max_total);
        if len as u64 != t.total_states() {
            return Err(bad("table size does not match its header"));
        }
        let mut values = vec![0u8; len];
        f.read_exact(&mut values)?;
        t.values = values;
        Ok(t)
    }
}

/// The `r` smallest-first positions whose combinadic rank is `rank` (r is 1 to 3).
fn unrank(mut rank: u32, r: usize) -> [u8; 3] {
    let mut out = [0u8; 3];
    for i in (1..=r).rev() {
        let mut p = i as u32 - 1;
        while p + 1 < 26 && C[(p + 1) as usize][i] <= rank {
            p += 1;
        }
        out[i - 1] = p as u8;
        rank -= C[p as usize][i];
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::rules::{card_id, parse_state, PASS};
    use std::collections::HashMap;

    fn deal() -> [u8; 5] {
        ["Tiger", "Ox", "Crane", "Monkey", "Dragon"].map(|n| card_id(n).unwrap())
    }

    struct Lcg(u64);
    impl Lcg {
        fn next(&mut self, n: usize) -> usize {
            self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
            ((self.0 >> 33) as usize) % n
        }
    }

    #[test]
    fn rank_and_unrank_are_inverse_for_every_slice() {
        let t = Table::layout(deal(), 3);
        for s in &t.slices {
            // Every board of the slice, with the first card arrangement, then all 30 arrangements on a sample.
            let step = if s.states > 4_000_000 { 7 } else { 1 };
            let mut idx = s.offset;
            while idx < s.offset + s.states {
                let x = t.unindex(idx);
                assert_eq!(x.bb[0].count_ones() as usize, s.a);
                assert_eq!(x.bb[1].count_ones() as usize, s.b);
                assert_eq!(x.bb[0] & x.bb[1], 0, "no square holds two pieces");
                assert!(x.bb[0] & (1 << x.master[0]) != 0 && x.bb[1] & (1 << x.master[1]) != 0, "Masters are on their own pieces");
                assert!(x.cards_are_distinct());
                assert_eq!(t.index(&x), Some(idx), "slice {}v{} index {idx}", s.a, s.b);
                idx += step * 30 + 1; // an odd stride visits every arrangement
            }
        }
    }

    #[test]
    fn every_position_in_a_small_table_has_its_own_slot() {
        let t = Table::layout(deal(), 2);
        let mut seen = vec![false; t.total_states() as usize];
        for idx in 0..t.total_states() {
            let x = t.unindex(idx);
            let back = t.index(&x).unwrap();
            assert_eq!(back, idx);
            assert!(!seen[back as usize]);
            seen[back as usize] = true;
        }
    }

    #[test]
    fn swapping_is_an_involution_and_preserves_the_rules() {
        let t = Table::layout(deal(), 3);
        let mut rng = Lcg(1);
        for _ in 0..5000 {
            let x = t.unindex(rng.next(t.total_states() as usize) as u64);
            assert_eq!(swap(&swap(&x)), x);
            let sx = swap(&x);
            let mut a = MoveList::new();
            let mut b = MoveList::new();
            gen_moves(&x, &mut a);
            gen_moves(&sx, &mut b);
            assert_eq!(a.len, b.len, "the same number of moves from the swapped position");
            for &m1 in a.as_slice() {
                // The same move seen from the other side: squares turned half way round, the card unchanged.
                let m2 = if m1.from == PASS { m1 } else { Move { card: m1.card, from: 24 - m1.from, to: 24 - m1.to } };
                assert!(b.as_slice().contains(&m2), "swapped move {m2:?} is a legal move of the swapped position");
                let (n1, w1) = apply(&x, m1);
                let (n2, w2) = apply(&sx, m2);
                assert_eq!(swap(&n1), n2, "playing then swapping equals swapping then playing");
                assert_eq!(w1.map(|w| 1 - w), w2);
            }
        }
    }

    #[test]
    fn undoing_moves_finds_exactly_the_positions_that_lead_here() {
        // Forward: every move from x lands on some y, and x must be among y's predecessors.
        // Backward: every predecessor of y has a move to y. Together they pin the reverse generator down.
        let t = Table::layout(deal(), 3);
        let mut rng = Lcg(2);
        let mut preds = Vec::new();
        let (mut forward_checked, mut backward_checked) = (0, 0);
        for _ in 0..3000 {
            let x = t.unindex(rng.next(t.total_states() as usize) as u64);
            if !is_live(&x) {
                continue;
            }
            let mut list = MoveList::new();
            gen_moves(&x, &mut list);
            for &m in list.as_slice() {
                let (n, w) = apply(&x, m);
                if w.is_some() {
                    continue;
                }
                let y = swap(&n);
                t.predecessors(&y, &mut preds);
                assert!(preds.contains(&x), "move {m:?} from {x:?} is not undone");
                forward_checked += 1;
            }
            // Backward from a random position's own successor, to test every predecessor it reports.
            let m = list.moves[rng.next(list.len)];
            let (n, w) = apply(&x, m);
            if w.is_none() {
                let y = swap(&n);
                t.predecessors(&y, &mut preds);
                let mut seen = std::collections::HashSet::new();
                for p in preds.clone() {
                    assert!(seen.insert(p), "a predecessor is reported twice");
                    if !is_live(&p) {
                        continue;
                    }
                    let mut l = MoveList::new();
                    gen_moves(&p, &mut l);
                    let leads_here = l.as_slice().iter().any(|&pm| {
                        let (pn, pw) = apply(&p, pm);
                        pw.is_none() && swap(&pn) == y
                    });
                    assert!(leads_here, "predecessor {p:?} has no move to {y:?}");
                    backward_checked += 1;
                }
            }
        }
        assert!(forward_checked > 3000 && backward_checked > 3000, "{forward_checked} {backward_checked}");
    }

    /// An independent solver for k = 1 that shares nothing with the table code except the move rules:
    /// it walks the position graph with a hash map and repeats until nothing changes.
    fn naive_solve_k1() -> HashMap<State, Value> {
        let t = Table::layout(deal(), 1);
        let states: Vec<State> = (0..t.total_states()).map(|i| t.unindex(i)).filter(is_live).collect();
        let mut succ: HashMap<State, Vec<Option<State>>> = HashMap::new();
        for x in &states {
            let mut l = MoveList::new();
            gen_moves(x, &mut l);
            succ.insert(*x, l.as_slice().iter().map(|&m| {
                let (n, w) = apply(x, m);
                if w.is_some() { None } else { Some(swap(&n)) }
            }).collect());
        }
        let mut val: HashMap<State, Value> = HashMap::new();
        for depth in 1u8.. {
            let mut changed = Vec::new();
            for x in &states {
                if val.contains_key(x) {
                    continue;
                }
                let next = &succ[x];
                if depth % 2 == 1 {
                    // A win in `depth` plies: an immediate win, or a move to a position lost in depth - 1.
                    let wins = next.iter().any(|s| match s {
                        None => depth == 1,
                        Some(y) => depth > 1 && val.get(y) == Some(&Value::Loss(depth - 1)),
                    });
                    if wins {
                        changed.push((*x, Value::Win(depth)));
                    }
                } else {
                    // A loss in `depth` plies: every move goes to a position won in at most depth - 1, one exactly so.
                    let all_lose = next.iter().all(|s| matches!(s, Some(y) if matches!(val.get(y), Some(Value::Win(_)))));
                    let deepest = next.iter().filter_map(|s| s.and_then(|y| match val.get(&y) { Some(Value::Win(d)) => Some(*d), _ => None })).max();
                    if all_lose && deepest == Some(depth - 1) {
                        changed.push((*x, Value::Loss(depth)));
                    }
                }
            }
            if changed.is_empty() && depth > 2 {
                break;
            }
            for (x, v) in changed {
                val.insert(x, v);
            }
        }
        for x in &states {
            val.entry(*x).or_insert(Value::Draw);
        }
        val
    }

    fn quiet(_: &str) {}

    #[test]
    fn k1_table_equals_an_independent_naive_solver() {
        let (table, stats) = Table::build(deal(), 1, 4, &quiet);
        let naive = naive_solve_k1();
        assert_eq!(naive.len() as u64, stats.slices[0].live);
        let mut counts = (0, 0, 0);
        for (x, v) in &naive {
            assert_eq!(table.probe(x), Some(*v), "position {x:?}");
            match v {
                Value::Win(_) => counts.0 += 1,
                Value::Loss(_) => counts.1 += 1,
                Value::Draw => counts.2 += 1,
            }
        }
        assert!(counts.0 > 0 && counts.1 > 0, "wins and losses both occur: {counts:?}");
    }

    #[test]
    fn k1_and_k2_tables_pass_the_forward_check_and_do_not_depend_on_threads() {
        let (one, _) = Table::build(deal(), 2, 1, &quiet);
        let (many, stats) = Table::build(deal(), 2, 8, &quiet);
        assert_eq!(one.values, many.values, "the thread count must not change a single entry");
        let report = many.verify(4, &quiet);
        assert_eq!(report.mismatches, 0, "{:?}", report.first);
        assert_eq!(report.checked, stats.slices.iter().map(|s| s.live).sum::<u64>());
        // Every position the build labelled is inside a table with a real outcome mix.
        assert!(stats.slices.iter().all(|s| s.wins + s.losses + s.draws == s.live));
    }

    #[test]
    fn a_corrupted_table_fails_the_forward_check() {
        let (mut table, _) = Table::build(deal(), 2, 4, &quiet);
        let live = (0..table.total_states()).find(|&i| table.values[i as usize] > 2).unwrap();
        table.values[live as usize] += 2; // a loss that is two plies longer than its moves say
        assert!(table.verify(4, &quiet).mismatches >= 1);
        table.values[live as usize] -= 2;
        let draw = (0..table.total_states()).find(|&i| table.values[i as usize] == 0 && is_live(&table.unindex(i))).unwrap();
        table.values[draw as usize] = 1; // pretend a drawn position is a win
        assert!(table.verify(4, &quiet).mismatches >= 1);
    }

    #[test]
    fn probe_agrees_for_both_sides_to_move() {
        let (table, _) = Table::build(deal(), 2, 4, &quiet);
        let id = |n: &str| card_id(n).unwrap();
        let mut board = ['.'; 25];
        board[0] = 'R';
        board[24] = 'B';
        let b: String = board.iter().collect();
        let red = parse_state(&b, "Tiger,Ox", "Crane,Monkey", "Dragon", "red").unwrap();
        let blue = parse_state(&b, "Tiger,Ox", "Crane,Monkey", "Dragon", "blue").unwrap();
        // Red to move and blue to move are different positions, but each must have an answer.
        assert!(table.probe(&red).is_some() && table.probe(&blue).is_some());
        // A position of the same shape seen from the other side gives the same value.
        assert_eq!(table.probe(&red), table.probe(&swap(&red)));
        let _ = id;
        // Outside the table: three pieces a side, or a card from another deal.
        let mut big = ['.'; 25];
        for sq in [0, 1, 2] { big[sq] = if sq == 2 { 'R' } else { 'r' }; }
        for sq in [22, 23, 24] { big[sq] = if sq == 22 { 'B' } else { 'b' }; }
        let s = parse_state(&big.iter().collect::<String>(), "Tiger,Ox", "Crane,Monkey", "Dragon", "red").unwrap();
        assert_eq!(table.probe(&s), None);
        let other = parse_state(&b, "Boar,Ox", "Crane,Monkey", "Dragon", "red").unwrap();
        assert_eq!(table.probe(&other), None);
    }

    #[test]
    fn a_saved_table_loads_back_identical_and_refuses_damage() {
        let (table, _) = Table::build(deal(), 1, 2, &quiet);
        let dir = std::env::temp_dir().join(format!("onitama-table-test-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("t.bin");
        table.save(&path).unwrap();
        let back = Table::load(&path).unwrap();
        assert_eq!((back.k, back.deal, &back.values), (table.k, table.deal, &table.values));
        let mut bytes = std::fs::read(&path).unwrap();
        bytes[0] ^= 1;
        std::fs::write(&path, &bytes).unwrap();
        assert!(Table::load(&path).is_err());
        bytes[0] ^= 1;
        bytes.truncate(bytes.len() - 5);
        std::fs::write(&path, &bytes).unwrap();
        assert!(Table::load(&path).is_err());
        std::fs::remove_dir_all(&dir).ok();
    }
    #[test]
    fn a_table_without_the_big_slices_is_exact_where_it_exists() {
        // k = 3 but at most 4 pieces in all: 1v1, 1v2, 1v3, 2v1, 2v2, 3v1. Quiet moves keep the piece counts and
        // captures only remove pieces, so nothing here depends on a slice that was left out.
        let (one, _) = Table::build_capped(deal(), 3, 4, 1, &quiet);
        let (many, stats) = Table::build_capped(deal(), 3, 4, 8, &quiet);
        assert_eq!(one.values, many.values, "the thread count must not change a single entry");
        assert_eq!(many.slices.len(), 6);
        let report = many.verify(4, &quiet);
        assert_eq!(report.mismatches, 0, "{:?}", report.first);
        assert_eq!(report.checked, stats.slices.iter().map(|s| s.live).sum::<u64>());
        // It must agree, position by position, with the table that has every slice up to 2 a side.
        let (full2, _) = Table::build(deal(), 2, 8, &quiet);
        let (checked, differ, first) = full2.compare_with(&many);
        assert!(checked > 1_000_000, "the comparison should cover the whole 2-a-side table, got {checked}");
        assert_eq!(differ, 0, "{first:?}");
    }

    #[test]
    fn a_table_with_a_cap_turns_away_positions_in_a_slice_it_does_not_hold() {
        let (table, _) = Table::build_capped(deal(), 3, 4, 4, &quiet);
        let place = |reds: &[usize], blues: &[usize]| {
            let mut board = ['.'; 25];
            for (n, &sq) in reds.iter().enumerate() {
                board[sq] = if n == 0 { 'R' } else { 'r' };
            }
            for (n, &sq) in blues.iter().enumerate() {
                board[sq] = if n == 0 { 'B' } else { 'b' };
            }
            parse_state(&board.iter().collect::<String>(), "Tiger,Ox", "Crane,Monkey", "Dragon", "red").unwrap()
        };
        assert!(table.probe(&place(&[0, 1], &[24, 23])).is_some(), "2v2 is stored");
        assert!(table.probe(&place(&[0], &[24, 23, 22])).is_some(), "1v3 is stored");
        assert!(table.probe(&place(&[0, 1, 2], &[24])).is_some(), "3v1 is stored");
        assert_eq!(table.probe(&place(&[0, 1, 2], &[24, 23])), None, "3v2 has five pieces, over the cap");
        assert_eq!(table.probe(&place(&[0, 1, 2], &[24, 23, 22])), None, "3v3 is over the cap");
        // The same for the side to move being blue.
        assert_eq!(table.probe(&swap(&place(&[0, 1, 2], &[24, 23]))), None);
    }

    #[test]
    fn a_capped_table_saves_and_loads_and_an_old_file_still_loads() {
        let (table, _) = Table::build_capped(deal(), 3, 3, 2, &quiet);
        let dir = std::env::temp_dir().join(format!("onitama-table-cap-test-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("capped.bin");
        table.save(&path).unwrap();
        let back = Table::load(&path).unwrap();
        assert_eq!((back.k, back.max_total, &back.values), (3, 3, &table.values));
        // A header that claims a cap the table does not have must not load (the sizes disagree).
        let mut bytes = std::fs::read(&path).unwrap();
        bytes[9] = 4;
        std::fs::write(&path, &bytes).unwrap();
        assert!(Table::load(&path).is_err());
        // The first file format had no cap: rebuild one by hand and check it still loads.
        let (full, _) = Table::build(deal(), 1, 2, &quiet);
        let mut old = Vec::new();
        old.extend_from_slice(b"ONITBL01");
        old.push(full.k as u8);
        old.extend_from_slice(&full.deal);
        old.extend_from_slice(&Table::card_fingerprint(&full.deal).to_le_bytes());
        old.extend_from_slice(&(full.values.len() as u64).to_le_bytes());
        old.extend_from_slice(&full.values);
        let old_path = dir.join("old.bin");
        std::fs::write(&old_path, &old).unwrap();
        let loaded = Table::load(&old_path).unwrap();
        assert_eq!((loaded.k, loaded.max_total, &loaded.values), (1, 2, &full.values));
        std::fs::remove_dir_all(&dir).ok();
    }
}
