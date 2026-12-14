//! Build (and optionally verify and save) the endgame table for one deal.
//!
//!   build_table <k> <card,card,card,card,card> [--max-total N] [--threads N] [--verify] [--save FILE] [--compare FILE]
//!
//! `--max-total N` keeps only slices with at most N pieces in all (3 with `--max-total 5` leaves out 3v3).
//! `--compare FILE` checks every position of this table against a bigger saved table of the same deal.
//!
//! Progress lines start with `PROGRESS:` so a job-board reader can pick the latest one.

use onitama_core::rules::card_id;
use onitama_core::table::Table;

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.len() < 2 {
        eprintln!("usage: build_table <k> <Card,Card,Card,Card,Card> [--max-total N] [--threads N] [--verify] [--save FILE] [--compare FILE]");
        std::process::exit(2);
    }
    let k: usize = args[0].parse().expect("k is 1, 2 or 3");
    let names: Vec<&str> = args[1].split(',').collect();
    assert_eq!(names.len(), 5, "a deal is five cards");
    let mut deal = [0u8; 5];
    for (i, n) in names.iter().enumerate() {
        deal[i] = card_id(n).unwrap_or_else(|| panic!("unknown card {n}"));
    }
    let mut threads = std::thread::available_parallelism().map(|n| n.get()).unwrap_or(1);
    let (mut verify, mut save, mut compare) = (false, None, None);
    let mut max_total = 2 * k;
    let mut i = 2;
    while i < args.len() {
        match args[i].as_str() {
            "--threads" => { threads = args[i + 1].parse().unwrap(); i += 1; }
            "--verify" => verify = true,
            "--save" => { save = Some(args[i + 1].clone()); i += 1; }
            "--max-total" => { max_total = args[i + 1].parse().expect("a number"); i += 1; }
            "--compare" => { compare = Some(args[i + 1].clone()); i += 1; }
            other => panic!("unknown option {other}"),
        }
        i += 1;
    }
    let log = |s: &str| println!("{s}");
    let layout = Table::layout_capped(deal, k, max_total);
    println!("deal {:?}, k = {k}, at most {max_total} pieces in all, {} states ({:.2} GB of values), {threads} threads", names, layout.total_states(), layout.total_states() as f64 / 1e9);
    let (table, stats) = Table::build_capped(deal, k, max_total, threads, &log);
    println!("RESULT build: setup {:.1}s, backward levels {:.1}s ({} plies, longest forced result {} plies)", stats.init_secs, stats.levels_secs, stats.levels, stats.max_depth);
    println!("slice   live positions      wins    losses     draws");
    for s in &stats.slices {
        println!("{}v{}  {:>16} {:>9} {:>9} {:>9}", s.a, s.b, s.live, s.wins, s.losses, s.draws);
    }
    if verify {
        let r = table.verify(threads, &log);
        println!("RESULT verify: {} positions checked in {:.1}s, {} mismatches {:?}", r.checked, r.secs, r.mismatches, r.first);
        if r.mismatches > 0 {
            std::process::exit(1);
        }
    }
    if let Some(p) = compare {
        let big = Table::load(std::path::Path::new(&p)).expect("load the table to compare with");
        let r = table.compare_with(&big);
        println!("RESULT compare: {} positions checked against {p}, {} differ {:?}", r.0, r.1, r.2);
        if r.1 > 0 {
            std::process::exit(1);
        }
    }
    if let Some(p) = save {
        table.save(std::path::Path::new(&p)).expect("save");
        println!("saved {p}");
    }
}
