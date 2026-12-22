import { useEffect, useState } from "react";
import { ArrowRight, X } from "lucide-react";
import { Profile, Summary, api, outcome, timeName } from "./types";

export function Account({
  close,
  done,
  register,
}: {
  close: () => void;
  done: () => Promise<void>;
  register: boolean;
}) {
  const [create, set] = useState(register),
    [error, err] = useState(""),
    [busy, setBusy] = useState(false);
  return (
    <div className="modal">
      <form
        className="card"
        onSubmit={async (e) => {
          e.preventDefault();
          const data = Object.fromEntries(new FormData(e.currentTarget));
          setBusy(true);
          try {
            await api(create ? "register" : "login", data);
            await done();
          } catch (e) {
            err((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        <div className="row">
          <h2>{create ? "Create account" : "Sign in"}</h2>
          <button
            className="plain"
            type="button"
            aria-label="Close"
            onClick={close}
          >
            <X />
          </button>
        </div>
        <p>Save your games and learning profile on this computer.</p>
        <label>
          Username
          <input
            name="name"
            autoComplete="username"
            autoFocus
            required
            pattern="[a-zA-Z0-9_\-]{3,32}"
            title="3–32 letters, numbers, underscores or hyphens"
          />
        </label>
        <label>
          Password
          <input
            name="password"
            autoComplete={create ? "new-password" : "current-password"}
            type="password"
            required
            minLength={8}
            maxLength={128}
            placeholder="At least 8 characters"
          />
        </label>
        {error && <strong className="error">{error}</strong>}
        <button className="primary" disabled={busy}>
          {create ? "Create account" : "Sign in"}
        </button>
        <button
          type="button"
          className="plain"
          onClick={() => {
            set(!create);
            err("");
          }}
        >
          {create
            ? "Already registered? Sign in"
            : "New here? Create an account"}
        </button>
      </form>
    </div>
  );
}

export function History({
  open,
  add,
  error,
}: {
  open: (id: number) => void;
  add: (() => void) | null;
  error: (s: string) => void;
}) {
  const [games, list] = useState<Summary[]>([]);
  useEffect(() => {
    api<Summary[]>("games")
      .then(list)
      .catch((e) => error(e.message));
  }, []);
  return (
    <section className="card page">
      <div className="row">
        <h1>Games</h1>
        {add && <button onClick={add}>New game</button>}
      </div>
      {!games.length && <p>No games yet.</p>}
      {games.map((g) => (
        <button className="history" key={g.id} onClick={() => open(g.id)}>
          <span>
            <b>{outcome(g)}</b>
            <small>{new Date(g.started * 1000).toLocaleString()}</small>
          </span>
          <span>
            {g.color}
            <small>{timeName(g.base, g.inc)}</small>
          </span>
          <span>{g.reason || "Resume"}</span>
          <ArrowRight size={18} />
        </button>
      ))}
    </section>
  );
}

const pct = (n: number, d = 1) => (d ? ((100 * n) / d).toFixed(1) + "%" : "—");
export function Learning({ error }: { error: (s: string) => void }) {
  const [p, set] = useState<Profile>(),
    [reset, confirm] = useState(false);
  function load() {
    api<Profile>("profile")
      .then(set)
      .catch((e) => error(e.message));
  }
  useEffect(load, []);
  if (!p) return <p>Loading profile…</p>;
  const h = p.habits;
  return (
    <section className="card page">
      <div className="row">
        <h1>Player profile</h1>
        <small>
          {p.model} · v{p.version}
        </small>
      </div>
      <div className="stats">
        {Object.entries({
          Games: p.games,
          Wins: p.wins,
          Draws: p.draws,
          Losses: p.losses,
          "Win rate": pct(p.wins, p.games),
        }).map(([k, v]) => (
          <div key={k}>
            <small>{k}</small>
            <strong>{v}</strong>
          </div>
        ))}
      </div>
      <h3>Play style</h3>
      <p>
        Local rating estimate <b>{p.games ? Math.round(p.rating) : "—"}</b> ·
        Confidence {pct(p.confidence)} · Average move{" "}
        {p.moves ? (p.seconds / p.moves).toFixed(1) + "s" : "—"}
      </p>
      {!p.moves && (
        <p>
          Finish a game with moves to start learning. Results update
          immediately. Detailed patterns appear after analysis.
        </p>
      )}
      {!!p.moves && (
        <div className="habits">
          {Object.entries(h)
            .filter(([k]) => k !== "clock used % total")
            .map(([k, v]) => (
              <div key={k}>
                {k} <b>{v}</b>
              </div>
            ))}
          {h["timed moves"] > 0 && (
            <div>
              Average starting time spent per move{" "}
              <b>{(h["clock used % total"] / h["timed moves"]).toFixed(1)}%</b>
            </div>
          )}
        </div>
      )}
      {!!Object.keys(p.contexts).length && (
        <>
          <h3>Errors by position</h3>
          <p>Positions can have multiple tags. Tactical tags are estimates.</p>
          <table>
            <thead>
              <tr>
                <th>Situation</th>
                <th>Moves</th>
                <th>Avg.</th>
                <th>Errors</th>
                <th>Blunders</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(p.contexts).map(([key, r]) => (
                <tr key={key}>
                  <td>{key}</td>
                  <td>{r.n}</td>
                  <td>{(r.seconds / r.n).toFixed(1)}s</td>
                  <td>{pct(r.errors, r.n)}</td>
                  <td>{pct(r.blunders, r.n)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      {!!Object.keys(p.results).length && (
        <>
          <h3>Repertoire and endgames</h3>
          <p>
            Results by move sequence, pawn structure and ending. A draw earns
            half a point.
          </p>
          <table>
            <thead>
              <tr>
                <th>Position</th>
                <th>Games</th>
                <th>Score</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(p.results).map(([key, r]) => (
                <tr key={key}>
                  <td>{key}</td>
                  <td>{r.n}</td>
                  <td>{pct(r.points, r.n)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      <h3>Reset learning</h3>
      <p>
        Clears current statistics and learned patterns. Saved games, profile
        snapshots and audit events stay on this computer.
      </p>
      {reset ? (
        <div className="dual">
          <button onClick={() => confirm(false)}>Cancel</button>
          <button
            className="danger"
            onClick={async () => {
              try {
                await api("profile/reset", {});
                load();
              } catch (e) {
                error((e as Error).message);
              }
              confirm(false);
            }}
          >
            Confirm reset
          </button>
        </div>
      ) : (
        <button onClick={() => confirm(true)}>Reset profile</button>
      )}
    </section>
  );
}

export function About() {
  return (
    <article className="card page">
      <h1>How REAL AI works</h1>
      <h3>Full-strength Stockfish</h3>
      <p>
        Stockfish 19 runs locally at skill 20 without a rating limit. It
        searches three candidate moves by default. The goal is to make winning
        against it extremely difficult. A win is never mathematically guaranteed
        for either side.
      </p>
      <h3>What changes with practice</h3>
      <p>
        After each game, the app counts your results by opening, pawn structure
        and endgame. It also records time use, exchanges, checks and where you
        lose material or evaluation. Tactical patterns such as forks and pins
        are estimates. They can be wrong.
      </p>
      <p>
        Within 10 centipawns of the top move, your error rates can break a close
        tie. For example, if you often miss tactics in complex positions when
        low on time, the engine can favor a move that gives you more choices. It
        keeps forced mates and protects positive scores. Search scores are
        estimates, so even close alternatives have risk.
      </p>
      <h3>How games are scored</h3>
      <p>
        Analysis compares the evaluation before and after each move. Losing 75
        centipawns is a mistake, 150 a blunder. Dropping from at least +2.50 to
        under +0.75 is labeled a missed win. Accuracy averages an exponential
        score based on evaluation loss. The rating is a local Elo-like estimate
        against one fixed opponent. Confidence reflects the number of games, not
        rating precision.
      </p>
      <h3>Does adaptation win more?</h3>
      <p>
        No advantage was demonstrated. Against 24 simulated players with
        occasional errors, adaptive play had 13 wins, 8 draws, 2 losses and 1
        unfinished game. Plain Stockfish had 15 wins, 6 draws, no losses and 3
        unfinished games. Both won all 16 games against more error-prone
        simulations. These short searches do not predict your results.
      </p>
      <p>
        Your games stay on this computer. Every result counts, including your
        wins. Reset learning from Profile to start fresh.
      </p>
    </article>
  );
}
