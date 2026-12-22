# Playing REAL AI Chess

## First game

1. Run `.\start.cmd` in the project folder. Visit [the local board](http://127.0.0.1:8765/).
2. Choose White, Black or Random and a time control. Rapid is the default. Custom accepts minutes and an increment in seconds. Untimed removes both clocks.
3. Under **Game options**, optionally allow takebacks or paste a standard FEN. A FEN carries no earlier repetition history.
4. Select **Start game**. Create a local username with 3 to 32 letters, digits, underscores or hyphens and a password of 8 to 128 characters. Returning players can sign in instead. Registration signs you in and starts the selected game.

When playing Black, wait for Stockfish's first move. A custom position follows the active color in its FEN. Clocks start immediately. The server continues counting when you close the tab, sign out or stop the program. Use **Games** to reopen a saved game. One ongoing game per account is allowed by default.

## Board controls

- Select a piece and a destination or drag between squares. Dots indicate legal destinations. Rings indicate captures. Highlighted squares mark the last move. A red square marks the checked king.
- To castle, move the king to its destination. For en passant, select the empty square behind the pawn. On promotion choose a queen, rook, bishop or knight.
- Enable **Pre-moves** to queue one reply during an engine turn. The preview assumes a pass by the opponent and is unavailable while the engine is in check. Select **Cancel** to clear the queue. Actual legality is checked after the engine moves. Reconnecting or leaving the board can clear the queue.
- Each player row shows captured pieces and any material lead. Pawn, knight, bishop, rook and queen count as 1, 3, 3, 5 and 9. The clock with the dark background is running.
- Flip the board or switch sounds below the controls. **Copy FEN** exports the displayed position, including a position reached while browsing history.
- Select SAN moves or use arrow keys and history buttons. Return to **Latest** to resume play. Time keeps running during history navigation. **Undo** is available only when takebacks were enabled at setup.

## End a game

Select **Draw** on your turn and confirm to offer an agreement. The engine accepts when it evaluates your advantage at 150 centipawns or more. A declined offer cannot be repeated on the same turn. You can keep playing while it evaluates. **Claim draw** appears for a valid repetition or fifty-move claim. If a qualifying intended move is needed, the button shows it. Fivefold repetition, 75 moves, stalemate and insufficient material are automatic.

Select **Resign** and confirm to concede. If the engine fails twice, check its executable and settings, then use **Retry**. Results, including wins from imported positions, count in your profile.

## Review and privacy

Download the PGN from **Moves**. When the review finishes, click the graph to inspect a position. Above the center line favors White. The graph compresses large advantages. Accuracy measures your moves only. A game without any moves by you has no accuracy score.

Open **Profile** to see results, time use, openings, positional habits and error rates. Tactical tags estimate patterns and may overlap. Profile updates after review can take several seconds. Finish active games before resetting. Resetting clears current statistics and learning, while saved games, historical snapshots and audit events remain.

Use the account button to sign out. There is no password recovery or cloud backup. Back up the database with the server stopped. Anyone who has access to database files may read game histories. Keep your local database and credentials out of Git.
