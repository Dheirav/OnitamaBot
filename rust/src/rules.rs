//! Board, cards, move generation and move application.
//!
//! Squares are numbered `y * 5 + x`, with x = 0..4 for files a..e and y = 0..4
//! for ranks 1..5, so a1 = 0, e1 = 4, a5 = 20, e5 = 24. Red starts on rank 1
//! and moves toward higher y, blue starts on rank 5 and moves toward lower y.

use crate::cards_data::{MOVES, NAMES, N_CARDS, STAMP};
use std::sync::OnceLock;

pub const RED: u8 = 0;
pub const BLUE: u8 = 1;
/// Marks a pass in `Move::from` and `Move::to`.
pub const PASS: u8 = 255;
/// The Temple Arch each player starts on, which the *other* player must reach.
pub const ARCH: [u8; 2] = [2, 22];
/// No legal move list is ever longer: 2 cards x 5 pawns x 4 offsets.
pub const MAX_MOVES: usize = 40;

#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct Move {
    pub card: u8,
    pub from: u8,
    pub to: u8,
}

impl Move {
    pub fn is_pass(&self) -> bool {
        self.from == PASS
    }
}

/// Everything that decides what can happen next. Both hands and the spare are
/// public in the real game, so nothing here is hidden. `Eq` and `Hash` cover
/// the whole thing, which is exactly the repetition rule's idea of a position.
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct State {
    /// Pawns of each colour as a 25-bit board, Master included.
    pub bb: [u32; 2],
    /// Square of each Master. Stale once that Master has been captured, but
    /// the game is over by then and the state is never searched further.
    pub master: [u8; 2],
    /// Each hand as two card ids in ascending order, so two states with the
    /// same cards in a different order are the same state.
    pub hands: [[u8; 2]; 2],
    pub spare: u8,
    pub turn: u8,
}

pub struct MoveList {
    pub moves: [Move; MAX_MOVES],
    pub len: usize,
}

impl MoveList {
    pub fn new() -> Self {
        MoveList { moves: [Move { card: 0, from: 0, to: 0 }; MAX_MOVES], len: 0 }
    }
    #[inline]
    pub fn push(&mut self, m: Move) {
        self.moves[self.len] = m;
        self.len += 1;
    }
    pub fn as_slice(&self) -> &[Move] {
        &self.moves[..self.len]
    }
}

impl Default for MoveList {
    fn default() -> Self {
        Self::new()
    }
}

/// `dest[card][player][square]`: where a pawn on `square` could land with
/// `card`, as a bitboard, before removing squares held by its own side.
pub struct Tables {
    pub dest: [[[u32; 25]; 2]; N_CARDS],
    /// `src[card][player][square]`: the squares a pawn could have come from to land on `square`
    /// with `card`, which is `dest` read backwards. Used to undo moves in the endgame tables.
    pub src: [[[u32; 25]; 2]; N_CARDS],
}

pub fn tables() -> &'static Tables {
    static T: OnceLock<Tables> = OnceLock::new();
    T.get_or_init(|| {
        let mut dest = [[[0u32; 25]; 2]; N_CARDS];
        let mut src = [[[0u32; 25]; 2]; N_CARDS];
        for card in 0..N_CARDS {
            for player in 0..2 {
                // A card is read from the owner's seat, so blue flips both axes.
                let s: i32 = if player == 0 { 1 } else { -1 };
                for sq in 0..25i32 {
                    let (x, y) = (sq % 5, sq / 5);
                    for &(forward, right) in MOVES[card] {
                        let (nx, ny) = (x + right as i32 * s, y + forward as i32 * s);
                        if (0..5).contains(&nx) && (0..5).contains(&ny) {
                            dest[card][player][sq as usize] |= 1 << (ny * 5 + nx);
                            src[card][player][(ny * 5 + nx) as usize] |= 1 << sq;
                        }
                    }
                }
            }
        }
        Tables { dest, src }
    })
}

pub fn card_id(name: &str) -> Option<u8> {
    NAMES.iter().position(|n| n.eq_ignore_ascii_case(name)).map(|i| i as u8)
}

pub fn card_name(id: u8) -> &'static str {
    NAMES[id as usize]
}

pub fn square_name(sq: u8) -> String {
    format!("{}{}", (b'a' + sq % 5) as char, sq / 5 + 1)
}

pub fn parse_square(text: &str) -> Option<u8> {
    let b = text.as_bytes();
    if b.len() != 2 || !(b'a'..=b'e').contains(&b[0].to_ascii_lowercase()) || !(b'1'..=b'5').contains(&b[1]) {
        return None;
    }
    Some((b[1] - b'1') * 5 + (b[0].to_ascii_lowercase() - b'a'))
}

pub fn format_move(m: Move) -> String {
    if m.is_pass() {
        format!("{} pass", card_name(m.card))
    } else {
        format!("{} {}-{}", card_name(m.card), square_name(m.from), square_name(m.to))
    }
}

fn sorted(a: u8, b: u8) -> [u8; 2] {
    if a <= b { [a, b] } else { [b, a] }
}

impl State {
    /// The standard starting position for a given deal. `first` is the player
    /// to move, which in the real game is the spare card's stamp colour.
    pub fn initial(red: [u8; 2], blue: [u8; 2], spare: u8, first: u8) -> State {
        State {
            bb: [0b11111, 0b11111 << 20],
            master: [ARCH[0], ARCH[1]],
            hands: [sorted(red[0], red[1]), sorted(blue[0], blue[1])],
            spare,
            turn: first,
        }
    }

    pub fn first_player_for(spare: u8) -> u8 {
        STAMP[spare as usize]
    }

    /// True when the five cards are all different, which every real deal is.
    pub fn cards_are_distinct(&self) -> bool {
        let mut all = [self.hands[0][0], self.hands[0][1], self.hands[1][0], self.hands[1][1], self.spare];
        all.sort_unstable();
        all.windows(2).all(|w| w[0] != w[1])
    }

    pub fn pieces(&self) -> u32 {
        self.bb[0].count_ones() + self.bb[1].count_ones()
    }
}

/// Every legal move for the player to move, ordered by card id, then pawn
/// square, then destination square. If there is none, the player must pass
/// and still swap a card, so there is one pass per card in hand.
pub fn gen_moves(s: &State, out: &mut MoveList) {
    out.len = 0;
    let me = s.turn as usize;
    let own = s.bb[me];
    let t = tables();
    for &card in &s.hands[me] {
        let mut pawns = own;
        while pawns != 0 {
            let from = pawns.trailing_zeros() as u8;
            pawns &= pawns - 1;
            let mut d = t.dest[card as usize][me][from as usize] & !own;
            while d != 0 {
                let to = d.trailing_zeros() as u8;
                d &= d - 1;
                out.push(Move { card, from, to });
            }
        }
    }
    if out.len == 0 {
        for &card in &s.hands[me] {
            out.push(Move { card, from: PASS, to: PASS });
        }
    }
}

pub fn is_legal(s: &State, m: Move) -> bool {
    let mut list = MoveList::new();
    gen_moves(s, &mut list);
    list.as_slice().contains(&m)
}

/// Play a move that has already been checked. Returns the new state and the
/// winner, if the move ended the game.
pub fn apply(s: &State, m: Move) -> (State, Option<u8>) {
    let me = s.turn as usize;
    let opp = 1 - me;
    let mut n = *s;
    let mut winner = None;
    if m.from != PASS {
        let from_bit = 1u32 << m.from;
        let to_bit = 1u32 << m.to;
        n.bb[me] = (n.bb[me] & !from_bit) | to_bit;
        if n.bb[opp] & to_bit != 0 {
            n.bb[opp] &= !to_bit;
            if s.master[opp] == m.to {
                winner = Some(me as u8); // Way of the Stone, by any pawn
            }
        }
        if s.master[me] == m.from {
            n.master[me] = m.to;
            if m.to == ARCH[opp] {
                winner = Some(me as u8); // Way of the Stream, only the Master counts
            }
        }
    }
    // The used card goes to the opponent's side and becomes the next spare,
    // while the mover takes the old spare into hand for next turn.
    let h = s.hands[me];
    let kept = if h[0] == m.card { h[1] } else { h[0] };
    n.hands[me] = sorted(kept, s.spare);
    n.spare = m.card;
    n.turn = opp as u8;
    (n, winner)
}

/// Count the paths of exactly `depth` plies. A move that wins ends its path,
/// the same rule the Python engine applies, so the two counts must match.
pub fn perft(s: &State, depth: u32) -> u64 {
    if depth == 0 {
        return 1;
    }
    let mut list = MoveList::new();
    gen_moves(s, &mut list);
    let mut total = 0;
    for &m in list.as_slice() {
        let (n, winner) = apply(s, m);
        total += if winner.is_some() || depth == 1 { 1 } else { perft(&n, depth - 1) };
    }
    total
}

/// A compact text form that Python can build and compare: 25 characters from
/// a1 to e5 (`r`/`R` red pawn/Master, `b`/`B` blue, `.` empty), then the red
/// hand, blue hand, spare and side to move.
pub fn format_state(s: &State) -> String {
    let mut board = String::with_capacity(25);
    for sq in 0..25u8 {
        let bit = 1u32 << sq;
        board.push(if s.bb[0] & bit != 0 {
            if s.master[0] == sq { 'R' } else { 'r' }
        } else if s.bb[1] & bit != 0 {
            if s.master[1] == sq { 'B' } else { 'b' }
        } else {
            '.'
        });
    }
    format!(
        "{} {},{} {},{} {} {}",
        board,
        card_name(s.hands[0][0]),
        card_name(s.hands[0][1]),
        card_name(s.hands[1][0]),
        card_name(s.hands[1][1]),
        card_name(s.spare),
        if s.turn == RED { "red" } else { "blue" }
    )
}

/// Parse `board red-hand blue-hand spare turn`, the inverse of `format_state`.
pub fn parse_state(board: &str, red: &str, blue: &str, spare: &str, turn: &str) -> Result<State, String> {
    if board.len() != 25 {
        return Err("board needs 25 characters".into());
    }
    let mut bb = [0u32; 2];
    let mut master = [None, None];
    for (sq, ch) in board.chars().enumerate() {
        let (side, is_master) = match ch {
            'r' => (0, false),
            'R' => (0, true),
            'b' => (1, false),
            'B' => (1, true),
            '.' | '+' => continue,
            other => return Err(format!("bad board character {other:?}")),
        };
        bb[side] |= 1 << sq;
        if is_master {
            if master[side].is_some() {
                return Err("two Masters of one colour".into());
            }
            master[side] = Some(sq as u8);
        }
    }
    let master = [master[0].ok_or("red has no Master")?, master[1].ok_or("blue has no Master")?];
    let pair = |text: &str| -> Result<[u8; 2], String> {
        let mut it = text.split(',');
        let a = it.next().and_then(card_id).ok_or(format!("unknown card in {text:?}"))?;
        let b = it.next().and_then(card_id).ok_or(format!("unknown card in {text:?}"))?;
        if it.next().is_some() {
            return Err(format!("a hand has exactly two cards: {text:?}"));
        }
        Ok(sorted(a, b))
    };
    let s = State {
        bb,
        master,
        hands: [pair(red)?, pair(blue)?],
        spare: card_id(spare).ok_or(format!("unknown card {spare:?}"))?,
        turn: match turn {
            "red" => RED,
            "blue" => BLUE,
            _ => return Err("side to move is red or blue".into()),
        },
    };
    if !s.cards_are_distinct() {
        return Err("the five cards must all be different".into());
    }
    Ok(s)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn id(name: &str) -> u8 {
        card_id(name).unwrap()
    }

    fn deal() -> State {
        State::initial([id("Tiger"), id("Ox")], [id("Crane"), id("Monkey")], id("Dragon"), RED)
    }

    /// A 25-character board from (square, piece) pairs, everything else empty.
    fn board(pieces: &[(&str, char)]) -> String {
        let mut b = ['.'; 25];
        for &(sq, ch) in pieces {
            b[parse_square(sq).unwrap() as usize] = ch;
        }
        b.iter().collect()
    }

    /// The test deal with the given pieces: red holds Tiger and Ox, blue Crane and Monkey, Dragon spare.
    fn pos(pieces: &[(&str, char)], turn: &str) -> State {
        parse_state(&board(pieces), "Tiger,Ox", "Crane,Monkey", "Dragon", turn).unwrap()
    }

    fn mv(card: &str, from: &str, to: &str) -> Move {
        Move { card: id(card), from: parse_square(from).unwrap(), to: parse_square(to).unwrap() }
    }

    fn move_names(s: &State) -> Vec<String> {
        let mut l = MoveList::new();
        gen_moves(s, &mut l);
        l.as_slice().iter().map(|&m| format_move(m)).collect()
    }

    #[test]
    fn card_ids_are_alphabetical_and_round_trip() {
        for i in 0..N_CARDS as u8 {
            assert_eq!(card_id(card_name(i)), Some(i));
        }
        assert_eq!(card_name(0), "Boar");
        assert!(NAMES.windows(2).all(|w| w[0] < w[1]));
        assert_eq!(card_id("dRaGoN"), card_id("Dragon"), "names are matched without regard to case");
        assert_eq!(card_id("Turtle"), None);
    }

    #[test]
    fn squares_round_trip() {
        assert_eq!(parse_square("a1"), Some(0));
        assert_eq!(parse_square("E5"), Some(24));
        assert_eq!(square_name(22), "c5");
        for sq in 0..25u8 {
            assert_eq!(parse_square(&square_name(sq)), Some(sq));
        }
        assert_eq!(parse_square("f1"), None);
        assert_eq!(parse_square("a6"), None);
        assert_eq!(parse_square("a"), None);
    }

    #[test]
    fn the_start_position_is_the_standard_one() {
        let s = deal();
        assert_eq!(s.bb, [0b11111, 0b11111 << 20]);
        assert_eq!(s.master, [parse_square("c1").unwrap(), parse_square("c5").unwrap()]);
        assert_eq!(format_state(&s), "rrRrr...............bbBbb Ox,Tiger Crane,Monkey Dragon red");
        // Tiger: five pawns two forward (the step back leaves the board). Ox: five pawns one forward, while its
        // sideways and backward steps leave the board or land on a neighbour. The Python engine also gives 10.
        let mut l = MoveList::new();
        gen_moves(&s, &mut l);
        assert_eq!(l.len, 10);
    }

    #[test]
    fn state_text_round_trips() {
        let s = deal();
        let text = format_state(&s);
        let p: Vec<&str> = text.split(' ').collect();
        assert_eq!(parse_state(p[0], p[1], p[2], p[3], p[4]).unwrap(), s);
        assert!(parse_state(p[0], "Tiger,Tiger", p[2], p[3], p[4]).is_err(), "duplicate cards are refused");
        assert!(parse_state("short", p[1], p[2], p[3], p[4]).is_err());
        assert!(parse_state(&board(&[("a1", 'r')]), p[1], p[2], p[3], p[4]).is_err(), "a Master is required");
    }

    #[test]
    fn hand_order_does_not_matter() {
        let a = parse_state(&board(&[("a1", 'R'), ("e5", 'B')]), "Tiger,Ox", "Crane,Monkey", "Dragon", "red").unwrap();
        let b = parse_state(&board(&[("a1", 'R'), ("e5", 'B')]), "Ox,Tiger", "Monkey,Crane", "Dragon", "red").unwrap();
        assert_eq!(a, b);
    }

    #[test]
    fn red_reads_a_card_forward_and_blue_reads_it_the_other_way() {
        // Tiger is two forward and one back. Red forward is up the board, blue forward is down.
        let red = parse_state(&board(&[("c2", 'r'), ("a1", 'R'), ("e5", 'B')]), "Tiger,Ox", "Crane,Monkey", "Dragon", "red").unwrap();
        assert!(move_names(&red).contains(&"Tiger c2-c4".to_string()));
        assert!(move_names(&red).contains(&"Tiger c2-c1".to_string()));
        let blue = parse_state(&board(&[("c4", 'b'), ("a1", 'R'), ("e5", 'B')]), "Ox,Dragon", "Tiger,Crane", "Monkey", "blue").unwrap();
        assert!(move_names(&blue).contains(&"Tiger c4-c2".to_string()));
        assert!(move_names(&blue).contains(&"Tiger c4-c5".to_string()));
    }

    #[test]
    fn a_pawn_cannot_land_on_its_own_side_or_leave_the_board_but_can_capture() {
        let s = pos(&[("a1", 'R'), ("a2", 'r'), ("a3", 'b'), ("e5", 'B')], "red");
        let names = move_names(&s);
        assert!(!names.contains(&"Ox a1-a2".to_string()), "own pawn in the way");
        assert!(names.contains(&"Tiger a1-a3".to_string()), "jumps over the pawn on a2 and captures on a3");
        assert!(names.iter().all(|n| !n.contains("-a0") && !n.ends_with("-f")), "nothing leaves the board");
        for n in &names {
            let to = n.rsplit('-').next().unwrap();
            assert!(parse_square(to).is_some(), "{n} lands on a real square");
        }
    }

    #[test]
    fn capturing_the_master_wins_for_any_pawn() {
        let s = pos(&[("a1", 'r'), ("e1", 'R'), ("a3", 'B')], "red");
        let m = mv("Tiger", "a1", "a3");
        assert!(is_legal(&s, m));
        assert_eq!(apply(&s, m).1, Some(RED));
    }

    #[test]
    fn capturing_a_student_does_not_end_the_game() {
        let s = pos(&[("a1", 'r'), ("e1", 'R'), ("a3", 'b'), ("e5", 'B')], "red");
        let (n, w) = apply(&s, mv("Tiger", "a1", "a3"));
        assert_eq!(w, None);
        assert_eq!(n.bb[1].count_ones(), 1, "the captured Student is gone");
        assert_eq!(n.master[1], parse_square("e5").unwrap());
    }

    #[test]
    fn only_the_master_wins_on_the_enemy_arch() {
        // The blue arch is c5. A Student stepping on it wins nothing.
        let s = pos(&[("c4", 'r'), ("a1", 'R'), ("e5", 'B')], "red");
        let student = mv("Ox", "c4", "c5");
        assert!(is_legal(&s, student));
        assert_eq!(apply(&s, student).1, None);
        // The Master doing the same thing wins.
        let s = pos(&[("c4", 'R'), ("a1", 'r'), ("e5", 'B')], "red");
        assert_eq!(apply(&s, student).1, Some(RED));
        // Blue's Master wins on the red arch c1, not on its own.
        let s = parse_state(&board(&[("c2", 'B'), ("a1", 'R')]), "Tiger,Ox", "Crane,Monkey", "Dragon", "blue").unwrap();
        assert_eq!(apply(&s, mv("Crane", "c2", "c1")).1, Some(BLUE));
    }

    #[test]
    fn a_master_on_its_own_arch_can_be_captured() {
        let s = pos(&[("c4", 'r'), ("a1", 'R'), ("c5", 'B')], "red");
        assert_eq!(apply(&s, mv("Ox", "c4", "c5")).1, Some(RED));
    }

    #[test]
    fn the_card_exchange_follows_the_rulebook() {
        let s = deal();
        let m = mv("Tiger", "a1", "a3");
        let (n, w) = apply(&s, m);
        assert_eq!(w, None);
        assert_eq!(n.spare, id("Tiger"), "the used card becomes the spare");
        assert!(n.hands[0].contains(&id("Dragon")) && n.hands[0].contains(&id("Ox")), "mover keeps the other card and takes the old spare");
        assert!(!n.hands[0].contains(&id("Tiger")));
        assert_eq!(n.hands[1], s.hands[1], "the opponent's hand is untouched");
        assert_eq!(n.turn, BLUE);
        assert!(n.hands[0][0] < n.hands[0][1], "hands stay sorted");
        assert!(n.cards_are_distinct());
    }

    #[test]
    fn a_player_with_no_move_passes_and_still_swaps() {
        // Red owns every square, so every landing is its own pawn. (Real cards never get this stuck, so the
        // position is artificial, but it exercises the pass path of the generator and of `apply`.)
        let s = State { bb: [(1 << 25) - 1, 0], master: [12, 0], hands: [[id("Ox"), id("Tiger")], [id("Crane"), id("Monkey")]], spare: id("Dragon"), turn: RED };
        let names = move_names(&s);
        assert_eq!(names, vec!["Ox pass", "Tiger pass"]);
        let (n, w) = apply(&s, Move { card: id("Ox"), from: PASS, to: PASS });
        assert_eq!(w, None);
        assert_eq!(n.bb, s.bb, "a pass moves no pawn");
        assert_eq!(n.spare, id("Ox"));
        assert!(n.hands[0].contains(&id("Dragon")) && n.hands[0].contains(&id("Tiger")));
        assert_eq!(n.turn, BLUE);
    }

    #[test]
    fn perft_counts_paths_and_stops_at_a_win() {
        let s = deal();
        let mut l = MoveList::new();
        gen_moves(&s, &mut l);
        assert_eq!(perft(&s, 1), l.len as u64);
        assert!(perft(&s, 3) > perft(&s, 2));
        // One move from winning: the winning path counts once and is not expanded.
        let s = pos(&[("a1", 'r'), ("e1", 'R'), ("a3", 'B')], "red");
        assert_eq!(perft(&s, 2), {
            let mut l = MoveList::new();
            gen_moves(&s, &mut l);
            l.as_slice().iter().map(|&m| if apply(&s, m).1.is_some() { 1 } else { perft(&apply(&s, m).0, 1) }).sum::<u64>()
        });
    }
}
