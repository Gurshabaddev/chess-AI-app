# Architecture

## Local runtime

One Uvicorn process serves the Vite production bundle and FastAPI on loopback. React keeps transient UI state such as board orientation, selected square, history cursor and a single optional pre-move. No client computes legal chess moves or decides game outcomes. The API is documented at [/docs](http://127.0.0.1:8765/docs).

The service is designed for one local server process. It uses a process-local lock around short database transactions, a worker scheduler, local rate counters and an engine pool. Multiple Uvicorn workers or multiple servers on the same database are unsupported. All searches and password hashing run outside the database lock.

| Path | Responsibility |
| --- | --- |
| backend/main.py | Accounts, sessions, request validation, REST and live WebSockets |
| backend/db.py and backend/migrations | SQLAlchemy schema and versioned Alembic migrations |
| backend/game.py | Rules adapter, results, clocks, history, practice positions and PGN |
| backend/worker.py | Resumable engine turns, draw offers, flags and reviews |
| engine/uci.py | Local Stockfish configuration, process pool, timeout and retry |
| engine/profile.py | Player statistics, move scoring and review labels |
| engine/benchmark.py | Paired simulations with fixed seeds |
| frontend/src | Board, setup, history, practice, profile and explanatory page |
| tests | Same suite on SQLite and PostgreSQL |

## State and access

Users have unique normalized names and Argon2id password hashes. An opaque random seven-day token is sent in an HttpOnly SameSite=Strict cookie. The sessions table stores its SHA-256 digest and expiration. Logout deletes the session. Origin and host checks guard the local API. Socket reads check session validity and ownership repeatedly. The per-minute limits include 20 account attempts per client IP, 15 starts, 180 game commands, 60 socket connections and 5 resets per account. Limits reset when the process restarts.

- `users` and `sessions` identify the owner. POST `/api/guest` creates a session-only identity outside the registered username alphabet. POST `/api/save-guest` upgrades that identity with a password hash, preserves its user ID and rotates the token. Guest records remain local after expiry.
- `chess_games` holds initial FEN, color, time control, remaining times, running timestamp, result, review state, revision, model version and starting profile snapshot.
- `chess_moves` stores ordered UCI, SAN, resulting FEN, clocks, elapsed time and analysis. The game and ply number pair is unique. The nullable `insight` column added by migration `d39cd4785381` holds the short review line and any recorded tie-breaking decision.
- `chess_profiles` holds each current aggregate and version. `chess_profile_events` records logins, starts, takebacks, results, learning and resets.
- `chess_engine_logs` holds candidate scores, depth, choice, supporting tags, retry count and errors. It is internal to the server.

The server replays UCI history from the initial FEN to preserve repetition rights. It rejects stale revisions, wrong turns, illegal moves and missing promotion choices. python-chess handles move generation and adjudication. Threefold and fifty-move claims can include an intended legal move. Fivefold repetition and 75 moves end the game automatically, subject to checkmate precedence. A flag against insufficient mating material is a draw.

A move charges elapsed wall time since the last saved turn and credits the increment. A background tick checks flags even without an open browser. An outage counts against the side to move. A game action and its corresponding writes commit together. Restoring a takeback removes the user's last turn and any reply, restores saved clocks and advances the revision.

## Transport and engine lifecycle

Register, login, logout, me, games, profile and profile/reset live under `/api`. POST to `/api/games/{id}` with a revision, action and optional UCI move. GET retrieves state. Append `/pgn` for export. The owner can use the same command format on `/api/live/{id}`. On connection and revision changes the socket sends a full snapshot. Between changes it sends remaining times about every 300 ms. Reconnect always starts with a new snapshot.

The scheduler picks up pending searches and reviews on restart. Each game has at most one job and one engine process. Warm processes expire after 60 idle seconds or earlier on eviction. Jobs calculate outside transactions and commit only if the revision still matches. Engine failure or timeout closes that process and triggers one new attempt. Persistent failure pauses play or marks analysis failed and exposes Retry. The app never substitutes a random move.

On finish, the result and rating update immediately. A review evaluates the initial board and every subsequent position, always in White's perspective. It writes labels and merges statistics once. A reset during a pending review prevents the old result from training the new profile. A game in progress uses its immutable base snapshot plus provisional loss samples from completed turns. Those provisional samples are replaced by the final review. Logs preserve the move choices, since multithreaded time-limited searches are not deterministic.

## Adaptation and practice

The game stores the selector version separately from the player's profile revision. New games use `profile-3`. An older game in progress keeps its original selector. The current selector considers only tied scores and preserves the first forced mate. It compares repeated error patterns and opening, ending or structure results to the player's own averages. It ignores factors shared by both candidate positions. The report gives the thresholds and measurements.

Live moves carry no analysis to the client. Completed reviews include the first five half-moves of Stockfish's main variation where available. A saved adaptive choice includes the competing top move from the live search and the evidence used at that time. A later single-line review can rank the moves differently. The `tips` action backfills legacy reviews and skips rating, accuracy and profile updates.

GET `/api/games?practice=true` projects exercise counts for the owner's completed reviews. GET `/api/games/{id}/practice/{number}` uses a one-based ply number, verifies the mover and returns legal moves plus server-generated frames for the saved variation. The React practice panel compares attempts locally. It never posts game moves. A loss of at least 35 centipawns qualifies for the queue when the suggested move differs. A player can also retry smaller differences directly from the review. GET `/api/games/{id}/pgn?annotated=true` adds labels and side variations to a PGN copy.

## Environment settings

Set these in PowerShell before launching. Use paths on this computer.

| Name | Default | Effect |
| --- | --- | --- |
| DATABASE_URL | SQLite chess.db | SQLAlchemy SQLite or PostgreSQL URL |
| STOCKFISH_PATH | downloaded Stockfish | Local UCI executable |
| ENGINE_THREADS | up to 4 | Threads per process |
| ENGINE_HASH | 128 | MiB of hash per process |
| ENGINE_JOBS | 2 | Concurrent processes across games |
| ACTIVE_LIMIT | 1 | Active games per user |
| MULTIPV | 3 | Candidate count. Use 1 for the top line alone |
| MOVE_SECONDS | 1.5 | Maximum search seconds, reduced in timed play to about 1/22 of the remaining time |
| MOVE_DEPTH | 0 | Positive depth target. Untimed depth searches have a 30-second safety limit. Timed searches also respect the clock budget |
| REVIEW_SECONDS | 0.12 | Time per post-game position |
| OPENING_BOOK | unset | Optional local Polyglot file. A matching candidate gets a small tie preference |
| SYZYGY_PATH | unset | Optional directory containing local tablebases |
| SECURE_COOKIE | 0 | Set to 1 only when serving via HTTPS |

Stockfish uses Skill Level 20 and UCI_LimitStrength false. Time, hardware, MultiPV and search depth influence practical playing strength. Invalid paths or unsupported engine options can stop play. Fix the environment and restart before retrying.
