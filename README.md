# REAL AI Chess

Play local chess against Stockfish 19. Learn from your games by retrying missed moves on the board. The engine also learns from your history and can use repeated patterns to break exact ties between moves. A win is never mathematically guaranteed.

This is a standalone web app inspired by the [previous Python desktop project](https://github.com/gsingh21-be24/Chess-Ai-python-). It uses a new React board, original SVG pieces, FastAPI, python-chess and a local UCI engine. It has no trading dependencies.

## Start on Windows

Install 64-bit Python 3.12 including the Windows `py` launcher and Node.js 22.12+ with npm. Download and extract this repo, or clone it with Git. From the project folder run this in PowerShell.

```powershell
.\start.cmd
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/). Click **Start game** and choose a local account or **Continue as guest**. Use **Save account** to keep guest games before signing out, clearing cookies or reaching the seven-day session limit. Keep the terminal open during play. Ctrl+C stops the server. Use the same command next time.

On first launch, the script creates a Python virtual environment, installs dependencies, downloads the official Windows x64 Stockfish 19 archive, verifies its SHA-256 checksum, builds the UI and applies Alembic migrations. Later launches use the installed files. There is no cloud service, API key or runtime download. The default database is `chess.db` next to this file. Use an untimed game if you expect to pause. Timed games continue while disconnected or shut down.

If you already have a working local Stockfish executable, set `$env:STOCKFISH_PATH` to its absolute path before first launch. The supplied setup targets Windows x64. Use Stockfish 19 for the version displayed in the UI.

**Updating an existing installation** — Stop the server, back up `chess.db`, pull the latest code and run `.\start.cmd` again. The launcher rebuilds changed frontend sources offline using installed dependencies. The database migration preserves your games. Refresh the browser after restarting. For changes to dependencies, rerun setup as described below.

## Play and review

- White, Black or random, six time settings, increments, FEN setup, optional pre-moves and takebacks.
- Move by click, touch or drag. Browse SAN, check captured pieces, flip the board and export FEN or PGN.
- Switch between light and dark modes. Filter **Games** by result, your color or available exercises.
- Review the evaluation graph, move labels and accuracy. See which moves your history influenced and why. Export an annotated PGN with alternate lines.
- Select **Practice** to retry missed moves, get a hint or play through Stockfish's suggestion. Your result and profile stay unchanged. View or reset learned statistics under **Profile**.

[User guide](docs/USER_GUIDE.md) · [Architecture and engine settings](docs/ARCHITECTURE.md) · [Test and benchmark report](docs/REPORT.txt)

## How well does adaptation work?

The engine runs at skill 20 with rating limiting off. It normally searches three variations. New games allow personalized choices only when the reported scores are identical. Forced mates keep Stockfish's first choice.

In [48 fresh paired simulations](docs/benchmark-v3.json), the current version won 35 games and plain Stockfish won 32. Three adaptive games and four baseline games reached the move cap unfinished. Both won all 16 games against more error-prone simulated players. Earlier versions allowing a small score loss won fewer games than the baseline. **An advantage against humans remains unproven.** The [report](docs/REPORT.txt) gives the complete results and commands.

## Development

After the first launch, stop the server before rebuilding.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
npm --prefix frontend run build
```

To repeat the setup after dependency changes run `py -3.12 setup_app.py`. To apply migrations explicitly run `.\.venv\Scripts\python.exe -m alembic upgrade head`.

For PostgreSQL, set `DATABASE_URL` to a local PostgreSQL URL such as `postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/real_chess` before startup. Create that database first. Use a separate database and the **TEST_DATABASE_URL** environment variable for PostgreSQL tests, then rerun pytest. The test role needs permission to create schemas. Without that variable each test uses a temporary SQLite file. Never commit credentials.

## Third-party software

Stockfish is downloaded separately from the [official release](https://github.com/official-stockfish/Stockfish/releases/tag/sf_19). See [Stockfish's GPL terms](https://github.com/official-stockfish/Stockfish#terms-of-use) and the [python-chess license](https://github.com/niklasf/python-chess#license). This repository does not contain an engine executable. See the report for licensing and redistribution details.
