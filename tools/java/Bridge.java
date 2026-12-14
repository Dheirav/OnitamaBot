// A headless line-based wrapper around Maximilian Bennedich's Onitama engine (github.com/maxbennedich/onitama),
// so tools/vs_java.py can ask it for moves without its JavaFX interface. Our own code, not part of that project.
//
// Reads commands from stdin, one per line, and answers on stdout:
//   cards                          -> one line per card of the original deck: NAME dx,dy dx,dy ... (the engine's own offsets)
//   go MS PLAYER BOARD A B C D E [DEPTH] -> "move CARD FROM TO SCORE DEPTH NODES" (or "none" when it has no move).
//                                     DEPTH caps his nominal search depth (his capture search still runs past it)
// PLAYER is 0 for red (bottom, rank 1) and 1 for blue. BOARD is 25 characters, rank 5 first, a to e within a rank:
// r/R red student/master, b/B blue student/master, '.' empty. A and B are red's cards, C and D blue's, E the spare.
// The search is the engine's own: one thread, no pondering, a transposition table sized by its own rule for the time.
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.util.List;

import onitama.ai.Searcher;
import onitama.ai.TranspositionTable;
import onitama.ai.pondering.PonderSearchStats;
import onitama.common.ILogger;
import onitama.model.Card;
import onitama.model.CardState;
import onitama.model.Deck;
import onitama.model.GameDefinition;
import onitama.model.Move;
import onitama.model.SearchParameters;

public class Bridge {
    public static void main(String[] args) throws Exception {
        ILogger quiet = new ILogger() {
            public void logSearch(String text) {}
            public void logPonder(List<PonderSearchStats> threadStats) {}
            public void logMove(String move) {}
        };
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in));
        String line;
        while ((line = in.readLine()) != null) {
            String[] t = line.trim().split("\\s+");
            if (t[0].equals("cards")) {
                for (Card c : Card.CARDS) {
                    if (c.deck != Deck.Original) continue;  // (Deck.Original.cards is empty until Card has loaded)
                    StringBuilder sb = new StringBuilder(c.name);
                    for (int i = 0; i < c.moves.length; i += 2) sb.append(' ').append(c.moves[i]).append(',').append(c.moves[i + 1]);
                    System.out.println(sb);
                }
                System.out.println("end");
            } else if (t[0].equals("go")) {
                int ms = Integer.parseInt(t[1]);
                int player = Integer.parseInt(t[2]);
                String board = t[3];
                Card[] cs = new Card[5];
                for (int i = 0; i < 5; i++) {
                    cs[i] = Card.getByName(t[4 + i]);
                    if (cs[i] == null) throw new IllegalArgumentException("unknown card " + t[4 + i]);
                }
                CardState state = new CardState(new Card[][] {{cs[0], cs[1]}, {cs[2], cs[3]}}, cs[4]);
                int depth = t.length > 9 ? Integer.parseInt(t[9]) : Searcher.MAX_NOMINAL_DEPTH;
                int bits = TranspositionTable.getSuggestedSize(depth, ms);
                Searcher s = new Searcher(new SearchParameters(bits, depth, ms), quiet, false);
                s.setState(player, board, state);
                s.start();
                Move m = s.getBestMove();
                if (m == null) System.out.println("none");
                else System.out.println("move " + m.card.name + " " + GameDefinition.getPosition(m.px, m.py) + " "
                        + GameDefinition.getPosition(m.nx, m.ny) + " " + m.score + " " + m.scoreSearchDepth + " " + m.nodesEvaluated);
            } else if (t[0].equals("quit")) {
                break;
            }
            System.out.flush();
        }
    }
}
