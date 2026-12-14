//! `tune`: make self-play games and fit the evaluation table from them (see src/tune.rs and src/pst.rs).
//!
//!   tune games --out DIR --games N [--seed S] [--nodes N] [--threads T] [--open MIN-MAX] [--max-plies N]
//!              [--weights "name=value ..."] [--pst FILE]
//!       The engine plays itself N times and writes every position with the game's result to DIR/games-<t>.txt, one
//!       file per thread. DIR/progress.txt is rewritten every two seconds for a progress reader. A game is fixed
//!       by the seed and its number, so the files are the same whatever the number of threads, apart from which
//!       file a game lands in.
//!   tune fit --data DIR[,DIR...] --out FILE [--iters N] [--l2 X] [--rate X] [--holdout N] [--threads T]
//!            [--no-cards] [--no-terms] [--keep-forced] [--skip-captures] [--every N]
//!       Fit the table to those games and write it to FILE. Prints how well it predicts the games it was not
//!       fitted on, next to the hand-made evaluation and to knowing nothing.
//!   tune show FILE
//!       Print a table as boards, far rank on top, as its owner sees it.
//!
//! A line of a games file is: game number, ply, the position as `format_state` writes it (board, red hand, blue
//! hand, spare, side to move), the search's score and depth for the side to move, and the game's result.

use onitama_core::eval::{evaluate, Weights};
use onitama_core::game::Outcome;
use onitama_core::pst::{Anchors, Pst, ANCHORS, KINDS, TERMS, WHO};
use onitama_core::rules::{apply, card_name, format_state, gen_moves, parse_state, MoveList, State};
use onitama_core::search::MATE_BOUND;
use onitama_core::tune::{fit, is_held, label, loss_of_scores, play_game, points_per_logit, Data, FitOptions, PlayOptions};
use std::collections::HashMap;
use std::io::{BufRead, BufWriter, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

/// `--name value` pairs and bare `--flags`.
struct Args {
    values: HashMap<String, String>,
    rest: Vec<String>,
}

/// The options that take no value. One that is read as on or off but is missing here would take the next word
/// as its value: on 14 Dec 2026 that made two switches given together run with only the first applied, and a
/// table was fitted under the wrong name. `Args::flag` refuses a name that is not in this list.
const FLAGS: [&str; 4] = ["no-cards", "no-terms", "keep-forced", "skip-captures"];

impl Args {
    fn parse(args: &[String], flags: &[&str]) -> Result<Args, String> {
        let (mut values, mut rest, mut i) = (HashMap::new(), Vec::new(), 0);
        while i < args.len() {
            match args[i].strip_prefix("--") {
                Some(name) if flags.contains(&name) => {
                    values.insert(name.to_string(), "1".to_string());
                }
                Some(name) => {
                    i += 1;
                    values.insert(name.to_string(), args.get(i).ok_or(format!("--{name} needs a value"))?.clone());
                }
                None => rest.push(args[i].clone()),
            }
            i += 1;
        }
        Ok(Args { values, rest })
    }

    fn text(&self, name: &str) -> Option<&str> {
        self.values.get(name).map(String::as_str)
    }

    fn flag(&self, name: &str) -> bool {
        assert!(FLAGS.contains(&name), "--{name} is read as on or off but is not in FLAGS");
        self.values.contains_key(name)
    }

    fn number<T: std::str::FromStr>(&self, name: &str, default: T) -> Result<T, String> {
        match self.text(name) {
            None => Ok(default),
            Some(v) => v.parse().map_err(|_| format!("--{name}: {v:?} is not a number")),
        }
    }

    fn only(&self, known: &[&str]) -> Result<(), String> {
        match self.values.keys().find(|k| !known.contains(&k.as_str())) {
            Some(k) => Err(format!("unknown option --{k}")),
            None => Ok(()),
        }
    }
}

fn now() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

fn weights_from(a: &Args) -> Result<Weights, String> {
    let mut w = Weights::PLAYING;
    if let Some(text) = a.text("weights") {
        for pair in text.split_whitespace() {
            let (name, value) = pair.split_once('=').ok_or(format!("expected name=value, got {pair:?}"))?;
            w.set(name, value.parse().map_err(|_| format!("{value:?} is not a whole number"))?)?;
        }
    }
    if let Some(file) = a.text("pst") {
        w.pst = Some(Box::leak(Box::new(Pst::load(Path::new(file))?)));
    }
    Ok(w)
}

fn games(a: &Args) -> Result<(), String> {
    a.only(&["out", "games", "seed", "nodes", "threads", "open", "max-plies", "weights", "pst"])?;
    let dir = PathBuf::from(a.text("out").ok_or("--out DIR is needed")?);
    let total: u64 = a.number("games", 1000)?;
    let seed: u64 = a.number("seed", 1)?;
    let threads: u64 = a.number("threads", 1u64)?.max(1);
    let (open_min, open_max) = match a.text("open").unwrap_or("2-8").split_once('-') {
        Some((lo, hi)) => (lo.parse::<u64>().map_err(|_| "--open MIN-MAX")?, hi.parse::<u64>().map_err(|_| "--open MIN-MAX")?),
        None => return Err("--open MIN-MAX".into()),
    };
    if open_min > open_max {
        return Err("--open MIN-MAX needs MIN no larger than MAX".into());
    }
    let o = PlayOptions { nodes: a.number("nodes", 20_000)?, open_min, open_max, max_plies: a.number("max-plies", 200)?, weights: weights_from(a)? };
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let (done, positions) = (AtomicU64::new(0), AtomicU64::new(0));
    let started = now();
    let report = |finished: bool| {
        let text = format!(
            "games {} of {total}\npositions {}\nstarted {started}\nupdated {}\nfinished {}\n",
            done.load(Ordering::Relaxed),
            positions.load(Ordering::Relaxed),
            now(),
            finished as u8
        );
        // Written whole to a second file and moved into place, so a reader never sees half of it.
        let tmp = dir.join("progress.tmp");
        if std::fs::write(&tmp, text).is_ok() {
            let _ = std::fs::rename(&tmp, dir.join("progress.txt"));
        }
    };
    report(false);
    std::thread::scope(|scope| -> Result<(), String> {
        let handles: Vec<_> = (0..threads)
            .map(|t| {
                let (dir, o, done, positions) = (&dir, &o, &done, &positions);
                scope.spawn(move || -> Result<(), String> {
                    let file = std::fs::File::create(dir.join(format!("games-{t}.txt"))).map_err(|e| e.to_string())?;
                    let mut out = BufWriter::new(file);
                    for index in (t..total).step_by(threads as usize) {
                        let g = play_game(seed, index, o);
                        for (i, s) in g.samples.iter().enumerate() {
                            writeln!(out, "{index} {} {} {} {} {}", g.opening + i, format_state(&s.state), s.score, s.depth, g.outcome.name())
                                .map_err(|e| e.to_string())?;
                        }
                        out.flush().map_err(|e| e.to_string())?;
                        positions.fetch_add(g.samples.len() as u64, Ordering::Relaxed);
                        done.fetch_add(1, Ordering::Relaxed);
                    }
                    Ok(())
                })
            })
            .collect();
        while handles.iter().any(|h| !h.is_finished()) {
            std::thread::sleep(std::time::Duration::from_secs(2));
            report(false);
        }
        for h in handles {
            h.join().map_err(|_| "a game thread panicked".to_string())??;
        }
        Ok(())
    })?;
    report(true);
    println!("{} games, {} positions, {} s", done.load(Ordering::Relaxed), positions.load(Ordering::Relaxed), now() - started);
    Ok(())
}

/// Can the side to move capture something? The search plays captures out before it trusts the evaluation, so these
/// positions can be left out of the fit.
fn can_capture(s: &State) -> bool {
    let mut list = MoveList::new();
    gen_moves(s, &mut list);
    let theirs = s.bb[1 - s.turn as usize];
    list.as_slice().iter().any(|m| !m.is_pass() && theirs & (1 << m.to) != 0)
}

fn fit_command(a: &Args) -> Result<(), String> {
    a.only(&["data", "out", "iters", "l2", "rate", "holdout", "threads", "no-cards", "no-terms", "keep-forced", "skip-captures", "every"])?;
    let out = a.text("out").ok_or("--out FILE is needed")?;
    let defaults = FitOptions::default();
    let o = FitOptions {
        iters: a.number("iters", defaults.iters)?,
        rate: a.number("rate", defaults.rate)?,
        l2_card: a.number("l2", defaults.l2_card)?,
        holdout: a.number("holdout", defaults.holdout)?,
        use_cards: !a.flag("no-cards"),
        use_terms: !a.flag("no-terms"),
        threads: a.number("threads", 1usize)?,
    };
    let (keep_forced, skip_captures) = (a.flag("keep-forced"), a.flag("skip-captures"));
    let every: u64 = a.number("every", 1u64)?.max(1);

    // Read every line, then put the games in order so the result does not depend on how they were split in files.
    let mut lines: Vec<(u64, u32, State, i32, Outcome)> = Vec::new();
    let (mut read, mut forced, mut capture) = (0u64, 0u64, 0u64);
    for (d, dir) in a.text("data").ok_or("--data DIR is needed")?.split(',').enumerate() {
        let mut files: Vec<PathBuf> = std::fs::read_dir(dir)
            .map_err(|e| format!("{dir}: {e}"))?
            .filter_map(|e| e.ok().map(|e| e.path()))
            .filter(|p| p.file_name().and_then(|n| n.to_str()).is_some_and(|n| n.starts_with("games-") && n.ends_with(".txt")))
            .collect();
        files.sort();
        if files.is_empty() {
            return Err(format!("{dir}: no games-*.txt files"));
        }
        for path in files {
            let file = std::fs::File::open(&path).map_err(|e| format!("{}: {e}", path.display()))?;
            for (n, line) in std::io::BufReader::new(file).lines().enumerate() {
                let line = line.map_err(|e| e.to_string())?;
                let w: Vec<&str> = line.split_whitespace().collect();
                let bad = || format!("{}: line {} is not a games line", path.display(), n + 1);
                if w.len() != 10 {
                    return Err(bad());
                }
                // Games from a second directory get numbers of their own, so two runs never share a game.
                let game: u64 = w[0].parse::<u64>().map_err(|_| bad())? + ((d as u64) << 40);
                let ply: u32 = w[1].parse().map_err(|_| bad())?;
                let s = parse_state(w[2], w[3], w[4], w[5], w[6])?;
                let score: i32 = w[7].parse().map_err(|_| bad())?;
                let outcome = match w[9] {
                    "red" => Outcome::Red,
                    "blue" => Outcome::Blue,
                    "draw" => Outcome::Draw,
                    _ => return Err(bad()),
                };
                read += 1;
                if !keep_forced && score.abs() >= MATE_BOUND {
                    forced += 1;
                    continue;
                }
                if skip_captures && can_capture(&s) {
                    capture += 1;
                    continue;
                }
                if (game + ply as u64) % every != 0 {
                    continue;
                }
                lines.push((game, ply, s, score, outcome));
            }
        }
    }
    lines.sort_by_key(|l| (l.0, l.1));
    let mut data = Data::new();
    let hand_made = Weights { qs: 0, tt: 0, ..Weights::PLAYING };
    let mut old_score = Vec::with_capacity(lines.len());
    let (mut wins, mut draws) = (0u64, 0u64);
    for (game, _, s, _, outcome) in &lines {
        let y = label(s, *outcome);
        data.push(*game, s, y);
        old_score.push(evaluate(s, &hand_made));
        wins += (y == 1.0) as u64;
        draws += (y == 0.5) as u64;
    }
    let games_seen = lines.iter().map(|l| l.0).collect::<std::collections::HashSet<_>>().len();
    drop(lines);
    println!("{read} positions read; left out: {forced} where the search saw a forced result, {capture} where the side to move could capture");
    println!(
        "{} positions kept, from {games_seen} games: the side to move won {:.1}%, drew {:.1}%",
        data.rows(),
        100.0 * wins as f64 / data.rows().max(1) as f64,
        100.0 * draws as f64 / data.rows().max(1) as f64
    );
    if data.rows() == 0 {
        return Err("nothing to fit".into());
    }

    let f = fit(&data, &o, &|line| println!("{line}"));
    let scale = points_per_logit(&f.theta)?;
    let anchors = Anchors::from_params(&f.theta, scale);
    Pst::new(&anchors)?;

    // Three yardsticks on the games left out: knowing only how often the side to move wins, the hand-made
    // evaluation at its best rate, and the fitted table.
    let held = |i: usize| is_held(data.game[i], o.holdout);
    let constant = vec![1; data.rows()];
    let (_, _, nothing) = loss_of_scores(&constant, &data.label, &|i| !held(i));
    let (old_points, old_fit, old_held) = loss_of_scores(&old_score, &data.label, &|i| !held(i));
    println!("positions fitted {}, left out {} (every {}th game)", f.train_rows, f.held_rows, o.holdout);
    println!("loss on the games left out (lower is better, 0.6931 is a coin toss):");
    println!("  knowing nothing about the position   {nothing:.5}");
    println!("  hand-made evaluation, best rate      {old_held:.5}   (fitted games {old_fit:.5}, {old_points:.0} points per unit of log-odds)");
    println!("  fitted table                         {:.5}   (fitted games {:.5}, largest slope left {:.1e})", f.held_loss, f.train_loss, f.slope);
    println!("one unit of log-odds is {scale:.1} points");

    let header = format!(
        "Onitama evaluation table (see src/pst.rs for what the numbers mean).\nFitted by `tune fit` from {} positions of self-play games (kept positions come from {} games, {}).\nLoss on the games left out: {:.5}. The hand-made evaluation: {:.5}. Knowing nothing: {:.5}.\nOptions: iters {} l2 {} cards {} terms {} keep-forced {} skip-captures {} every {}",
        f.train_rows,
        games_seen,
        a.text("data").unwrap_or(""),
        f.held_loss,
        old_held,
        nothing,
        o.iters,
        o.l2_card,
        o.use_cards,
        o.use_terms,
        keep_forced,
        skip_captures,
        every
    );
    std::fs::write(out, anchors.to_text(&header)).map_err(|e| format!("{out}: {e}"))?;
    println!("wrote {out}");
    Ok(())
}

fn show(a: &Args) -> Result<(), String> {
    let file = a.rest.first().ok_or("tune show FILE")?;
    let text = std::fs::read_to_string(file).map_err(|e| format!("{file}: {e}"))?;
    let t = Anchors::parse(&text)?;
    println!("{file}: one unit of log-odds is {:.1} points", t.scale);
    for (i, name) in TERMS.iter().enumerate() {
        println!("  {name:<11} full board {:>5}   bare board {:>5}", t.term[0][i], t.term[1][i]);
    }
    for who in 0..WHO {
        for kind in 0..2 {
            let rows: Vec<Vec<i32>> = (0..2).map(|anchor| (0..25).map(|sq| t.get(anchor, who, kind, sq)).collect()).collect();
            if rows.iter().flatten().all(|&v| v == 0) {
                continue;
            }
            let name = if who == 0 { "every piece".to_string() } else { format!("extra while holding {}", card_name((who - 1) as u8)) };
            println!("\n{name}, {}: {} board on the left, {} board on the right (far rank on top, a to e)", KINDS[kind], ANCHORS[0], ANCHORS[1]);
            for rank in (0..5).rev() {
                let row = |anchor: usize| (0..5).map(|file| format!("{:>5}", rows[anchor][rank * 5 + file])).collect::<String>();
                println!("  {}    {}", row(0), row(1));
            }
        }
    }
    // A table is easier to trust after seeing it score something familiar.
    let pst = Pst::new(&t)?;
    let start = onitama_core::tune::random_deal(&mut onitama_core::tune::Rng::new(1));
    let mut list = MoveList::new();
    gen_moves(&start, &mut list);
    let (after, _) = apply(&start, list.moves[0]);
    println!("\na starting position scores {} for the side to move, and {} for the other side after one move", pst.score(&start), pst.score(&after));
    Ok(())
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let result = match args.first().map(String::as_str) {
        Some("games") => Args::parse(&args[1..], &FLAGS).and_then(|a| games(&a)),
        Some("fit") => Args::parse(&args[1..], &FLAGS).and_then(|a| fit_command(&a)),
        Some("show") => Args::parse(&args[1..], &FLAGS).and_then(|a| show(&a)),
        _ => Err("usage: tune games|fit|show ... (see the top of src/bin/tune.rs)".into()),
    };
    if let Err(e) = result {
        eprintln!("tune: {e}");
        std::process::exit(1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn words(line: &str) -> Vec<String> {
        line.split(' ').map(String::from).collect()
    }

    #[test]
    fn an_option_without_a_value_does_not_take_the_next_word() {
        let a = Args::parse(&words("--no-cards --keep-forced --out x --iters 3 --skip-captures"), &FLAGS).unwrap();
        assert!(a.flag("no-cards") && a.flag("keep-forced") && a.flag("skip-captures") && !a.flag("no-terms"));
        assert_eq!(a.text("out"), Some("x"));
        assert_eq!(a.number("iters", 0usize), Ok(3));
    }

    #[test]
    fn an_option_with_a_value_still_needs_one() {
        assert_eq!(Args::parse(&words("--no-cards --out"), &FLAGS).err(), Some("--out needs a value".to_string()));
    }

    #[test]
    #[should_panic(expected = "is not in FLAGS")]
    fn reading_an_option_as_on_or_off_that_is_not_a_flag_is_refused() {
        Args::parse(&words("--no-cards"), &FLAGS).unwrap().flag("no-such-thing");
    }
}

