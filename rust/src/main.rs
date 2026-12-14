//! `onitama-engine`: a line-based protocol on stdin and stdout, so Python
//! (or anything else) can drive the Rust core without bindings or packages.
//!
//! One command per line, one reply per line, either `ok ...` or `err ...`.
//!
//!   new <red1> <red2> <blue1> <blue2> <spare> [red|blue]   start a game; the spare's stamp picks who moves first
//!   setpos <board25> <r1,r2> <b1,b2> <spare> <red|blue>    start from any position (the history restarts)
//!   play <card> <from> <to>  |  play <card> <from>-<to>  |  play <card> pass   play a move for the side to move
//!   undo                                                    take back the last move
//!   moves                                                   legal moves, separated by ';'
//!   state                                                   board, hands, spare, turn and result
//!   go <nodes> [maxdepth] [msec]                            search; reply has bestmove, score, depth, nodes. With msec the
//!                                                           search also stops when that many milliseconds have passed
//!   ponder <nodes> [msec]                                   think about the current position in the background and reply at
//!                                                           once, so the time the opponent takes is not wasted. It is the
//!                                                           search `go` runs, and what it works out stays in the table of
//!                                                           positions for the next `go`. Needs `weights tt=2`. Any command
//!                                                           ends it before it is answered
//!   ponder stop | ponder wait                               end it now, or wait until it has used its nodes or its msec; the
//!                                                           reply says how far it got
//!   table load <file> | table off                           use an endgame table in `go`, or stop using it
//!   table build <k> [threads] [maxtotal]                    build the table for the current game's five cards, k pieces a side, at most maxtotal in all
//!                                                           (1 to 3; k=2 takes about a second, k=3 minutes and 1.2 GB) and use it
//!   table save <file>                                       write the table in use to a file
//!   weights default | playing | name=value ...             set the evaluation weights used by `go` (see eval.rs).
//!                                                           tt=0 searches without a table of positions, tt=1 with one made
//!                                                           for each search, tt=2 with one kept from search to search.
//!                                                           threads=N searches with N threads sharing that table.
//!                                                           A new engine starts on `default`, the original evaluation;
//!                                                           `playing` is the best hand-made setting, and what the computer
//!                                                           opponent plays is `playing` and then `pst built-in`
//!   pst <file> | pst built-in | pst off                     use a fitted evaluation table in `go` (see pst.rs): from a file, the one
//!                                                           compiled in, or none. `weights default` and `weights playing` turn it
//!                                                           off, so send this after them
//!   probe                                                   the table's value for the current position
//!   perft <depth>                                           count move paths from the current position
//!   bench <nodes>                                           search the start of a fixed deal and report speed
//!   quit

use onitama_core::game::{Game, Outcome};
use onitama_core::rules::{
    card_id, format_move, format_state, parse_square, parse_state, perft, Move, MoveList, State, PASS,
};
use onitama_core::eval::Weights;
use onitama_core::pst::Pst;
use onitama_core::search::{ready_then_deadline, search, search_kept, search_timed, Limits, SearchResult, Tt, MATE_BOUND};
use onitama_core::table::{Table, Value};
use std::io::{self, BufRead, Write};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::thread::JoinHandle;
use std::time::Instant;

/// Slots in the table of positions that `weights tt=2` keeps between searches: 2^22 of 16 bytes, 64 MB.
const KEPT_LOG2: u32 = 22;

/// A search running on the opponent's time. It owns the table of positions until it is joined.
struct Pondering {
    stop: Arc<AtomicBool>,
    thread: JoinHandle<(SearchResult, Tt)>,
}

struct Engine {
    game: Option<Game>,
    /// The endgame table. Shared, not copied, with a search on the opponent's time.
    table: Option<Arc<Table>>,
    weights: Weights,
    /// The table of positions kept between searches (`weights tt=2`). It is made, empty, by whatever sets the
    /// engine up or makes the old one's scores wrong (`fresh_kept`). None when the settings keep no table, and
    /// while a search on the opponent's time has it.
    kept: Option<Tt>,
    pondering: Option<Pondering>,
    /// Positions and depth of the last search on the opponent's time, until a `go` or a `ponder stop` reports it.
    pondered: Option<(u64, u32)>,
}

impl Engine {
    /// End the search on the opponent's time, or with `wait` let it run out, and take the table of positions back.
    /// Returns whether there was one.
    fn collect(&mut self, wait: bool) -> bool {
        let Some(p) = self.pondering.take() else { return false };
        if !wait {
            p.stop.store(true, Ordering::Relaxed);
        }
        match p.thread.join() {
            Ok((r, tt)) => {
                self.kept = Some(tt);
                self.pondered = Some((r.nodes, r.depth));
            }
            // The search panicked and its table went with it: the next search starts from an empty one.
            Err(_) => self.pondered = None,
        }
        true
    }
}

/// `<card> pass`, `<card> a1 a3` and `<card> a1-a3` all mean what they say.
fn parse_move(card: &str, from: &str, to: Option<&str>) -> Result<Move, String> {
    let card = card_id(card).ok_or(format!("unknown card {card:?}"))?;
    if from.eq_ignore_ascii_case("pass") {
        return Ok(Move { card, from: PASS, to: PASS });
    }
    let (from, to) = match (from.split_once('-'), to) {
        (Some((a, b)), None) => (a, Some(b)),
        _ => (from, to),
    };
    let from = parse_square(from).ok_or(format!("not a square: {from:?}"))?;
    let to = to.ok_or("a move needs a destination square")?;
    let to = parse_square(to).ok_or(format!("not a square: {to:?}"))?;
    Ok(Move { card, from, to })
}

fn result_name(g: &Game) -> &'static str {
    g.outcome.map(Outcome::name).unwrap_or("none")
}

/// A new, empty table of positions to keep between searches, or None when the settings keep none.
///
/// It is made when the engine is set up and not when it is first asked to move. Making it writes 64 MB, which on
/// a busy machine takes a good part of a second. Inside `go` that time first came out of the move's clock, so a
/// first move was searched a few plies deep (found on 12 Dec 2026). The first fix started the clock after the
/// table was made, which gave the search its time back but added the wait to the move: on 14 Dec, 258 of 666
/// first moves took more than 1.6 s on a loaded machine, past the 1.5 s a move may take. Here the wait falls on
/// the command that sets the engine up, where nobody is waiting for a move.
fn fresh_kept(weights: &Weights) -> Option<Tt> {
    (weights.tt >= 2).then(|| Tt::kept(KEPT_LOG2))
}

fn handle(line: &str, engine: &mut Engine) -> Result<String, String> {
    let w: Vec<&str> = line.split_whitespace().collect();
    let cmd = *w.first().ok_or("empty command")?;
    // Whatever comes next may change the game, the weights or the tables, so the search on the opponent's time ends
    // first and gives the table of positions back. Only `ponder wait` lets it finish.
    let was_pondering = engine.collect(cmd == "ponder" && w.get(1) == Some(&"wait"));
    let Engine { game, table, weights, kept, pondering, pondered } = engine;
    if cmd == "ponder" && matches!(w.get(1).copied(), Some("stop") | Some("wait")) {
        return Ok(match pondered.take() {
            Some((n, d)) if was_pondering => format!("ok pondered {n} {d}"),
            _ => "ok not pondering".to_string(),
        });
    }
    let need = |n: usize| if w.len() < n + 1 { Err(format!("{cmd} needs {n} arguments")) } else { Ok(()) };
    match cmd {
        "new" => {
            need(5)?;
            let ids: Result<Vec<u8>, String> =
                w[1..6].iter().map(|n| card_id(n).ok_or(format!("unknown card {n:?}"))).collect();
            let ids = ids?;
            let first = match w.get(6) {
                Some(&"red") => 0,
                Some(&"blue") => 1,
                None => State::first_player_for(ids[4]),
                Some(other) => return Err(format!("first player is red or blue, not {other:?}")),
            };
            let s = State::initial([ids[0], ids[1]], [ids[2], ids[3]], ids[4], first);
            if !s.cards_are_distinct() {
                return Err("the five cards must all be different".into());
            }
            *game = Some(Game::new(s));
            Ok("ok".into())
        }
        "setpos" => {
            need(5)?;
            *game = Some(Game::new(parse_state(w[1], w[2], w[3], w[4], w[5])?));
            Ok("ok".into())
        }
            "bench" => {
                need(1)?;
                let budget: u64 = w[1].parse().map_err(|_| "bench needs a node count".to_string())?;
                let id = |n| card_id(n).unwrap();
                let s = State::initial([id("Tiger"), id("Ox")], [id("Crane"), id("Monkey")], id("Dragon"), 0);
                let t = Instant::now();
                let r = search(&[s], budget, 64);
                let secs = t.elapsed().as_secs_f64();
                Ok(format!(
                    "ok nodes {} depth {} seconds {:.3} nps {:.0}",
                    r.nodes,
                    r.depth,
                    secs,
                    r.nodes as f64 / secs.max(1e-9)
                ))
            }
        "table" => match w.get(1).copied() {
            Some("load") => {
                need(2)?;
                let t = Table::load(std::path::Path::new(w[2])).map_err(|e| format!("cannot load {}: {e}", w[2]))?;
                let msg = format!("ok table k {} states {}", t.k, t.values.len());
                *table = Some(Arc::new(t));
                *kept = fresh_kept(weights); // the old one's scores were made without this table
                Ok(msg)
            }
            Some("build") => {
                need(2)?;
                let k: usize = w[2].parse().ok().filter(|k| (1..=3).contains(k)).ok_or("k is 1, 2 or 3")?;
                // 0 means "all of them", so a caller can give max-total without choosing a thread count.
                let threads = match w.get(3).map(|n| n.parse::<usize>()) {
                    Some(Ok(n)) if n > 0 => n,
                    Some(Err(_)) => return Err("threads must be a number".into()),
                    _ => std::thread::available_parallelism().map_or(1, |n| n.get()),
                };
                let g = game.as_ref().ok_or("no game: send `new` or `setpos` first")?;
                let s = &g.states[0];
                let deal = [s.hands[0][0], s.hands[0][1], s.hands[1][0], s.hands[1][1], s.spare];
                let max_total: usize = match w.get(4) {
                    Some(n) => n.parse().ok().filter(|m| (2..=2 * k).contains(m)).ok_or("max total is from 2 up to 2k")?,
                    None => 2 * k,
                };
                let (t, stats) = Table::build_capped(deal, k, max_total, threads, &|_| {});
                let msg = format!("ok table k {} states {} seconds {:.2}", t.k, t.values.len(), stats.init_secs + stats.levels_secs);
                *table = Some(Arc::new(t));
                *kept = fresh_kept(weights);
                Ok(msg)
            }
            Some("save") => {
                need(2)?;
                let t = table.as_ref().ok_or("no table to save")?;
                t.save(std::path::Path::new(w[2])).map_err(|e| format!("cannot save {}: {e}", w[2]))?;
                Ok("ok".into())
            }
            Some("off") => {
                *table = None;
                *kept = fresh_kept(weights);
                Ok("ok".into())
            }
            _ => Err("table load <file>, table build <k> [threads] [maxtotal], table save <file> or table off".into()),
        },
        "weights" => {
            if w.get(1) == Some(&"default") {
                *weights = Weights::DEFAULT;
            } else if w.get(1) == Some(&"playing") {
                *weights = Weights::PLAYING;
            } else {
                let mut next = *weights;
                for pair in &w[1..] {
                    let (name, value) = pair.split_once('=').ok_or(format!("expected name=value, got {pair:?}"))?;
                    let value: i32 = value.parse().map_err(|_| format!("{value:?} is not a whole number"))?;
                    next.set(name, value)?;
                }
                *weights = next;
            }
            *kept = fresh_kept(weights); // a stored score is only right for the weights it was made with
            Ok(format!("ok {weights:?}"))
        }
        "pst" => {
            need(1)?;
            weights.pst = match w[1] {
                "off" => None,
                "built-in" => Some(Pst::built_in()),
                // Kept for the life of the process: a table is 15 KB and an engine loads a handful at most.
                file => Some(Box::leak(Box::new(Pst::load(std::path::Path::new(file))?))),
            };
            *kept = fresh_kept(weights);
            Ok(format!("ok {weights:?}"))
        }
        "quit" => Ok("ok bye".into()),
        _ => {
            let g = game.as_mut().ok_or("no game: send new or setpos first")?;
            match cmd {
                "play" => {
                    need(2)?;
                    g.play(parse_move(w[1], w[2], w.get(3).copied())?)?;
                    Ok(format!("ok result {}", result_name(g)))
                }
                "undo" => {
                    g.undo()?;
                    Ok("ok".into())
                }
                "moves" => {
                    let mut l = MoveList::new();
                    g.legal_moves(&mut l);
                    Ok(format!("ok {}", l.as_slice().iter().map(|&m| format_move(m)).collect::<Vec<_>>().join(";")))
                }
                "state" => Ok(format!("ok {} {}", format_state(g.state()), result_name(g))),
                "go" => {
                    need(1)?;
                    let budget: u64 = w[1].parse().map_err(|_| "go needs a node count".to_string())?;
                    let depth: u32 = match w.get(2) {
                        Some(d) => d.parse().map_err(|_| "maxdepth must be a number".to_string())?,
                        None => 64,
                    };
                    let ms: Option<u64> = match w.get(3) {
                        Some(ms) => Some(ms.parse().map_err(|_| "msec must be a number".to_string())?),
                        None => None,
                    };
                    if g.over() {
                        return Err("the game is over".into());
                    }
                    let r = if weights.tt >= 2 {
                        // The table is there already (`fresh_kept`). Should it ever not be, it is made before the
                        // clock starts and not inside it.
                        let (tt, deadline) = ready_then_deadline(|| kept.take().unwrap_or_else(|| Tt::kept(KEPT_LOG2)), ms);
                        let limits = Limits { budget, max_depth: depth, deadline, stop: None };
                        let (r, tt) = search_kept(&g.states, table.as_deref(), weights, &limits, tt);
                        *kept = Some(tt);
                        r
                    } else {
                        let (_, deadline) = ready_then_deadline(|| (), ms);
                        search_timed(&g.states, budget, depth, table.as_deref(), weights, deadline)
                    };
                    // How far the search on the opponent's time got before this one, if there was one.
                    let before = pondered.take().map_or(String::new(), |(n, d)| format!(" pondered {n} {d}"));
                    let verdict = if r.score >= MATE_BOUND {
                        "win"
                    } else if r.score <= -MATE_BOUND {
                        "loss"
                    } else {
                        "open"
                    };
                    Ok(format!(
                        "ok bestmove {} score {} depth {} nodes {} {}{}",
                        format_move(r.best.ok_or("no legal move")?),
                        r.score,
                        r.depth,
                        r.nodes,
                        verdict,
                        before
                    ))
                }
                "ponder" => match w.get(1).copied() {
                    Some(nodes) => {
                        let budget: u64 = nodes.parse().map_err(|_| "ponder needs a node count, stop or wait".to_string())?;
                        let ms: Option<u64> = match w.get(2) {
                            Some(ms) => Some(ms.parse().map_err(|_| "msec must be a number".to_string())?),
                            None => None,
                        };
                        if g.over() {
                            return Err("the game is over".into());
                        }
                        if weights.tt < 2 {
                            return Err("ponder needs weights tt=2: without a kept table of positions its work would be thrown away".into());
                        }
                        let (tt, deadline) = ready_then_deadline(|| kept.take().unwrap_or_else(|| Tt::kept(KEPT_LOG2)), ms);
                        let (history, table, weights) = (g.states.clone(), table.clone(), *weights);
                        let stop = Arc::new(AtomicBool::new(false));
                        let flag = stop.clone();
                        let thread = std::thread::Builder::new()
                            .stack_size(16 << 20)
                            .spawn(move || {
                                let limits = Limits { budget, max_depth: 64, deadline, stop: Some(&flag) };
                                search_kept(&history, table.as_deref(), &weights, &limits, tt)
                            })
                            .map_err(|e| format!("cannot start a thread: {e}"))?;
                        *pondering = Some(Pondering { stop, thread });
                        *pondered = None;
                        Ok("ok pondering".into())
                    }
                    None => Err("ponder <nodes> [msec], ponder stop or ponder wait".into()),
                },
                "probe" => {
                    let t = table.as_ref().ok_or("no table loaded")?;
                    Ok(match t.probe(g.state()) {
                        Some(Value::Win(d)) => format!("ok win {d}"),
                        Some(Value::Loss(d)) => format!("ok loss {d}"),
                        Some(Value::Draw) => "ok draw".to_string(),
                        None => "ok none".to_string(),
                    })
                }
                "perft" => {
                    need(1)?;
                    let d: u32 = w[1].parse().map_err(|_| "perft needs a depth".to_string())?;
                    Ok(format!("ok {}", perft(g.state(), d)))
                }
                other => Err(format!("unknown command {other:?}")),
            }
        }
    }
}

fn main() {
    let stdin = io::stdin();
    let mut out = io::stdout().lock();
    let mut engine = Engine { game: None, table: None, weights: Weights::DEFAULT, kept: None, pondering: None, pondered: None };
    for line in stdin.lock().lines() {
        let Ok(line) = line else { break };
        if line.trim().is_empty() {
            continue;
        }
        let reply = match handle(&line, &mut engine) {
            Ok(r) => r,
            Err(e) => format!("err {e}"),
        };
        let quit = line.trim() == "quit";
        if writeln!(out, "{reply}").and_then(|_| out.flush()).is_err() || quit {
            break;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn engine() -> Engine {
        Engine { game: None, table: None, weights: Weights::DEFAULT, kept: None, pondering: None, pondered: None }
    }

    fn say(e: &mut Engine, line: &str) -> String {
        handle(line, e).unwrap_or_else(|err| panic!("{line:?}: {err}"))
    }

    #[test]
    fn the_table_of_positions_is_made_by_the_setup_and_not_by_the_first_move() {
        let mut e = engine();
        say(&mut e, "weights playing");
        assert!(e.kept.is_none(), "these settings keep no table, so none is made");
        say(&mut e, "new Tiger Ox Crane Monkey Dragon");
        let file = std::env::temp_dir().join(format!("onitama-kept-test-{}.bin", std::process::id()));
        let file = file.to_str().unwrap().to_string();
        // Every command that sets the engine up, each from a state with no table, must leave one ready.
        let setup = ["weights tt=2".to_string(), "pst built-in".into(), "pst off".into(), "table build 1 1".into(), format!("table load {file}"), "table off".into()];
        for line in &setup {
            if line.starts_with("table load") {
                say(&mut e, &format!("table save {file}"));
            }
            e.kept = None;
            say(&mut e, line);
            assert!(e.kept.is_some(), "after {line:?} the table must be there before any move is asked for");
        }
        std::fs::remove_file(&file).unwrap();
        say(&mut e, "weights tt=1");
        assert!(e.kept.is_none());
    }

    #[test]
    fn a_change_of_setup_gives_an_empty_table_and_a_search_gives_a_used_one() {
        let mut e = engine();
        say(&mut e, "weights playing");
        say(&mut e, "weights tt=2");
        say(&mut e, "new Tiger Ox Crane Monkey Dragon");
        assert_eq!(e.kept.as_ref().unwrap().searches(), 0);
        say(&mut e, "go 20000");
        assert_eq!(e.kept.as_ref().unwrap().searches(), 1, "the search used the table that was waiting and gave it back");
        // What the old table holds was scored with the old settings, so it must not survive a change of them.
        for line in ["weights qs=2", "pst built-in", "table off"] {
            say(&mut e, "go 20000");
            assert!(e.kept.as_ref().unwrap().searches() > 0);
            say(&mut e, line);
            assert_eq!(e.kept.as_ref().unwrap().searches(), 0, "after {line:?}");
        }
    }
}

