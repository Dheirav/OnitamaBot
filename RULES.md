# Onitama rules (research notes, 9 Dec 2026)

Sources are third-party transcriptions of the rulebook (RulesPal, Lehi-Innovation, Ultra Board Games, Wikipedia), plus the official Arcane Wonders rulebook PDF (12 pages, 2015 print, https://arcanewonders.com/wp-content/uploads/2021/05/Onitama-Rulebook.pdf), which I downloaded and read on 9 Dec 2026. The PDF confirms the setup, turn, movement, capture, win and pass rules below. It does not contain a list of all 16 cards. Each fact is marked **sourced** (quoted or paraphrased from a page I read) or **not sourced**.

## Components

- 2 Master pawns, 8 Student pawns, a roll-up mat with Temple Arch squares marked, 16 Move cards. (sourced: RulesPal)
- Board is 5x5. (sourced: Lehi-Innovation states it, and the setup diagram in the official PDF shows a 5x5 grid with five pawns across each back row. The PDF text never says "5x5".)

## Setup

1. Each player takes 5 pawns of one colour: 1 Master and 4 Students. The Master goes on the Temple Arch nearest that player, with the 4 Students on the squares either side of it, so the whole back row is filled. (sourced; the "back row" reading comes from the 5x5 size, the text only says "as shown in the diagram")
2. Shuffle the 16 cards and deal 2 face up to each player.
3. Turn over a fifth card. The stamp in its lower right corner shows which colour moves first. (sourced)
4. That fifth card goes on the right side of the mat, from the first player's point of view. The other 11 cards go back in the box. (sourced)

Only 5 of the 16 cards are in play in any game, which is why each game has a different feel.

## A turn

1. **Move and attack.** Pick one of your two cards and move one pawn (Student or Master) by that card's pattern. The black square on the card is the pawn, the coloured squares are where it may land.
2. **Exchange.** Put the card you used on the left side of the mat, rotated 180 degrees to face the opponent. Take the card on the right side of your mat into your hand. You may use it from your next turn. (sourced)

So the card you just used reaches the opponent's side and becomes theirs after they move, and you refill from the card the opponent used last.

## Hidden information

There is none. Both players' two cards are placed face up in front of them and the spare card sits face up beside the mat, so everything is visible to both players at all times. (sourced: official PDF setup page, "Each player places both of their starting cards in front of them, face up", and the extra card is "face up" in the diagram)

## Movement and capture

- Pawns and Temple Arches never block a move. You can jump over anything. (sourced)
- You cannot move off the board or onto a square held by your own pawn. (sourced)
- Landing on an enemy pawn captures it and removes it from the game. Passing over it does not capture. (sourced)
- You must make a legal move if you have one, even if you do not want to. (sourced)

## Two ways to win (the game ends the moment either happens)

- **Way of the Stone:** capture the opponent's Master. Any of your pawns can do it, Student or Master. (sourced: RulesPal FAQ)
- **Way of the Stream:** move your own Master onto the opponent's Temple Arch. A Student on that square is a legal move but does not win. (sourced: RulesPal FAQ)

A Master standing on its own Temple Arch can still be captured. (sourced: RulesPal FAQ)

## Edge cases

- **No legal move:** you must pass. You still choose one of your two cards, put it on the left of the mat rotated, and take the card from the right. (sourced: RulesPal rulebook)
- **Draws and stalemate:** none of the sources has a draw rule, and the RulesPal FAQ says a stalemate cannot end the game. In theory a game can loop forever. (sourced for "no rule", the loop is my inference) I also searched for tournament conventions on 9 Dec 2026 and found no official Onitama tournament format, repetition rule or time-limit convention. Board Game Arena's Onitama page lists no draw or repetition rule either, and confirms the pass rule ("If you can't make a legal move, you must skip moving and still exchange"). The BoardGameGeek thread "Are there stalemates in Onitama?" returned 403, so it was not read. Any draw rule in a program is therefore a design choice (chess uses threefold repetition and shogi uses fourfold, which are possible models, not Onitama rules). **Decision (9 Dec 2026): use a threefold repetition draw in the program.** A "position" for this must include every pawn's square, both players' two cards, the spare card on the side, and whose turn it is, because the same pawns with different cards are a different position. This is a house rule, not an official one. A repeat is rare because the cards rotate, but it is possible: a small search (each side moves only one Student, no captures, Tiger and Ox against Crane and Monkey with Dragon spare, which is the starting hands from the official setup diagram) found a legal line that returns to the identical full position after 12 plies, which is 6 moves each. That shows a repeat can happen when both players avoid progress, not how often it happens in real play.
- **Moving into danger:** nothing forbids putting your Master where it can be captured. There is no check rule. (one source, chessvariants.org via a search summary, I could not open the page itself)

## Not sourced, check before coding

- **Mirroring.** The PDF never states it in words. Its setup diagram does show the cards in front of Player 2 (Crane and Monkey) upside down relative to Player 1's, so each player reads a card from their own seat, which means a card's "forward" points at the enemy for both players. That is my reading of the picture, not a quoted rule. A program should flip the offsets for one side.
- **Expansions** (Way of the Wind, Sensei's Path, Light and Shadow with the Ninja) change the rules and are out of scope here.

## The 16 cards

Offsets are (forward, right) in squares, where forward means toward the enemy for the player using the card. For the second player flip both signs. Negative forward is backward, negative right is left. The stamp is the colour in the card's bottom right corner. When a card is turned over as the fifth card, the player whose pawns match that colour moves first.

| Card | Moves (forward, right) | Stamp | Stamp source | Moves checked against |
|---|---|---|---|---|
| Tiger | (2,0) (-1,0) | blue | official PDF | official PDF + print-and-play PDF + Go library |
| Dragon | (1,-2) (1,2) (-1,-1) (-1,1) | red | official PDF | official PDF + print-and-play PDF + Go library |
| Frog | (1,-1) (0,-2) (-1,1) | red | confirmed by you on 9 Dec 2026 (matches the print-and-play PDF) | print-and-play PDF + Go library |
| Rabbit | (1,1) (0,2) (-1,-1) | red | official PDF (the print-and-play PDF says blue, it is wrong here) | official PDF + print-and-play PDF + Go library |
| Crab | (1,0) (0,-2) (0,2) | blue | print-and-play PDF only | print-and-play PDF + Go library |
| Elephant | (1,-1) (1,1) (0,-1) (0,1) | red | official PDF | official PDF + print-and-play PDF + Go library |
| Goose | (1,-1) (0,-1) (0,1) (-1,1) | blue | print-and-play PDF only | print-and-play PDF + Go library |
| Rooster | (1,1) (0,-1) (0,1) (-1,-1) | red | print-and-play PDF only | print-and-play PDF + Go library |
| Monkey | (1,-1) (1,1) (-1,-1) (-1,1) | blue | official PDF | print-and-play PDF + Go library |
| Mantis | (1,-1) (1,1) (-1,0) | red | print-and-play PDF only | print-and-play PDF + Go library |
| Horse | (1,0) (0,-1) (-1,0) | red | print-and-play PDF only | print-and-play PDF + Go library |
| Ox | (1,0) (0,1) (-1,0) | blue | official PDF | official PDF + print-and-play PDF + Go library |
| Crane | (1,0) (-1,-1) (-1,1) | blue | official PDF | print-and-play PDF + Go library |
| Boar | (1,0) (0,-1) (0,1) | red | print-and-play PDF only | print-and-play PDF + Go library |
| Eel | (1,-1) (0,1) (-1,-1) | blue | print-and-play PDF only | print-and-play PDF + Go library |
| Cobra | (1,1) (0,-1) (-1,1) | red | official PDF | official PDF + print-and-play PDF + Go library |

Counts: 9 red and 7 blue stamps with the Rabbit corrected, 8 and 8 in the print-and-play file as printed.

## How the card data was checked

- **Moves, all 16 cards.** Three sources agree on every card. They are the card grids in the Go package andersfylling/onitamago (https://pkg.go.dev/github.com/andersfylling/onitamago), the fan-made print-and-play sheet (tarsasjatekok.com, Hungarian and English, 46 pages, cards on pages 1 to 16, the rest are expansion cards), and for six cards (Tiger, Dragon, Elephant, Cobra, Ox, Rabbit) the card pictures in the official Arcane Wonders PDF. I read the print-and-play grids by eye from rendered images, and the Go grids were parsed by a script. Known mirror pairs (Horse/Ox, Goose/Rooster, Rabbit/Frog, Eel/Cobra, Mantis/Crane) also check out as exact mirrors. The Go library's own "rotated" constants were not used.
- **Mantis.** The print-and-play sheet captions this card "hangya / ant" in Hungarian, but its Portuguese name is Louva-Deus and the kanji is the mantis one, and the pattern is the Mantis pattern. Treat it as a caption slip.
- **Stamps.** The official PDF shows eight stamps, on Tiger, Ox, Crane and Monkey (blue) and Elephant, Cobra, Rabbit and Dragon (red). The print-and-play sheet agrees on seven of the eight and says Rabbit is blue, so it has at least one error. The other eight stamps (Crab, Horse, Eel, Rooster, Goose, Boar, Mantis, Frog) come from the print-and-play sheet alone, and the Frog is also confirmed by you.
- **Frog.** My guess from the mirror-pair pattern was that the official Frog stamp might be blue. You confirmed it is red, so the print-and-play value stands and the pattern guess was wrong.
- **Not checked.** The official PDF is a 2015 print, and later printings could differ. Nothing here was compared with a physical copy.

## Edge cases: what the official rulebook text supports

Read from the official PDF (pages 4 to 7 of the English rules). None of these four has its own sentence in the rulebook. Each is the plain reading of the sentences below, so the status is "implied", not "stated".

- **Any pawn can capture the Master.** Win text: "you must capture your opponent's Master pawn". Capture text: "If your pawn moves onto a square that is occupied by one of your opponent's pawns, the opponent's pawn is 'captured'". Step 1 says you move "one of your pawns (student or master)". Nothing limits the capture to one type of pawn.
- **A Master on its own Temple Arch can be captured.** The Temple Arch is a square like any other. The text only says arches "do not block the movement of your pawn" and gives no protection to a piece standing on one.
- **A Student on the enemy Temple Arch does not win.** The only arch win is "you must move your own Master pawn into your opponent's Temple Arch space". The only forbidden landings are off the board and onto your own pawn, so a Student may enter the arch but it does not end the game.
- **No check rule.** The text never mentions check. It says "If you have a legal move, you must take it", and the only things that make a move illegal are off the board and onto your own pawn. It also warns "Be careful that your opponent does not trap you in a position from which you cannot escape", which suggests the designers expect players to walk into danger.
