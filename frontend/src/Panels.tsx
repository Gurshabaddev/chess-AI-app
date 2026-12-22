import { useState, useEffect, useRef } from "react";
import {
  Zap,
  Timer,
  Clock3,
  Hourglass,
  Settings2,
  Infinity as Infinite,
  Shuffle,
  ChevronDown,
  Play,
  Flag,
  Handshake,
  Undo2,
  Download,
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
} from "lucide-react";
import { Config, Game, outcome, timeName } from "./types";
import { Piece } from "./Piece";
const choices = [
  { name: "Bullet", base: 60, inc: 0, icon: Zap },
  { name: "Blitz", base: 180, inc: 2, icon: Timer },
  { name: "Rapid", base: 600, inc: 0, icon: Clock3 },
  { name: "Classical", base: 1800, inc: 0, icon: Hourglass },
  { name: "Untimed", base: 0, inc: 0, icon: Infinite },
  { name: "Custom", base: 300, inc: 0, icon: Settings2 },
];
export function NewGame({
  cfg,
  change,
  begin,
  busy,
}: {
  cfg: Config;
  change: (cfg: Config) => void;
  begin: () => void;
  busy: boolean;
}) {
  const [mode, setMode] = useState(
    choices.find((c) => c.base === cfg.base && c.inc === cfg.inc)?.name ||
      "Custom",
  );
  return (
    <form
      className="card setup"
      onSubmit={(e) => {
        e.preventDefault();
        begin();
      }}
    >
      <h1>New game</h1>
      <fieldset>
        <legend>Play as</legend>
        <div className="grid3">
          {(["white", "random", "black"] as const).map((c) => (
            <button
              type="button"
              key={c}
              aria-pressed={cfg.color === c}
              onClick={() => change({ ...cfg, color: c })}
            >
              {c === "random" ? (
                <Shuffle size={20} />
              ) : (
                <Piece p={c === "white" ? "K" : "k"} />
              )}{" "}
              {c}
            </button>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend>Time control</legend>
        <div className="grid3 times">
          {choices.map(({ icon: Icon, name, base, inc }) => (
            <button
              type="button"
              key={name}
              aria-pressed={mode === name}
              onClick={() => {
                change({ ...cfg, base, inc });
                setMode(name);
              }}
            >
              <Icon size={19} />
              {name}
              {base && name !== "Custom" ? (
                <small>{timeName(base, inc)}</small>
              ) : (
                <small>{base ? "Set time" : "No clock"}</small>
              )}
            </button>
          ))}
        </div>
      </fieldset>
      {mode === "Custom" && (
        <div className="dual">
          <label>
            Minutes
            <input
              type="number"
              required
              min={1}
              max={1440}
              value={cfg.base / 60 || ""}
              onChange={(e) => change({ ...cfg, base: +e.target.value * 60 })}
            />
          </label>
          <label>
            Increment (sec)
            <input
              type="number"
              required
              min={0}
              max={600}
              value={cfg.inc}
              onChange={(e) => change({ ...cfg, inc: +e.target.value })}
            />
          </label>
        </div>
      )}
      <details>
        <summary>
          Game options <ChevronDown size={18} />
        </summary>
        <label className="toggle">
          <input
            type="checkbox"
            checked={cfg.takebacks}
            onChange={(e) => change({ ...cfg, takebacks: e.target.checked })}
          />{" "}
          Allow takebacks
        </label>
        <label>
          Starting position (FEN)
          <input
            placeholder="Standard starting position"
            value={cfg.fen}
            onChange={(e) => change({ ...cfg, fen: e.target.value })}
          />
        </label>
      </details>
      <button className="primary" disabled={busy}>
        <Play size={18} fill="currentColor" />
        Start game
      </button>
      <small className="note">
        Stockfish adapts to your play. No win is guaranteed.
      </small>
    </form>
  );
}

function Graph({ g, jump }: { g: Game; jump: (ply: number) => void }) {
  const values = [g.initial_cp ?? 0, ...g.moves.map((m) => m.cp ?? 0)];
  const n = values.length - 1;
  const xy = values
    .map((v, i) => [(i * 300) / n, 42 - 38 * Math.tanh(v / 350)].join(","))
    .join(" ");
  return (
    <div className="graph">
      <div className="row">
        <b>Your accuracy</b>
        <strong>{g.accuracy === null ? "—" : g.accuracy + "%"}</strong>
      </div>
      <svg
        aria-label="Evaluation by move, White above center"
        viewBox="0 0 300 84"
        onClick={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          jump(Math.round(((e.clientX - r.left) / r.width) * n));
        }}
      >
        <rect width="300" height="84" fill="#35443e" />
        <polygon points={"0,84 " + xy + " 300,84"} fill="#f1f4ef" />
        <path d="M0 42H300" stroke="#91a097" strokeDasharray="4 3" />
        <polyline fill="none" stroke="#56b080" strokeWidth="2" points={xy} />
      </svg>
      <small>Above center favors White. Select a point to review.</small>
    </div>
  );
}

type LiveProps = {
  g: Game;
  ply: number;
  jump: (n: number) => void;
  act: (action: string, uci?: string) => void;
  again: () => void;
  connected: boolean;
};
export function Live({ g, ply, jump, act, again, connected }: LiveProps) {
  const playing = g.result === "*",
    n = g.moves.length,
    first = g.initial.split(" ");
  const skip = first[1] === "b" ? 1 : 0;
  const active = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const button = active.current,
      list = button?.parentElement?.parentElement;
    if (!button || !list) return;
    const item = button.getBoundingClientRect(),
      box = list.getBoundingClientRect();
    if (item.bottom > box.bottom) list.scrollTop += item.bottom - box.bottom;
    if (item.top < box.top) list.scrollTop -= box.top - item.top;
  }, [ply]);
  const [confirm, setConfirm] = useState("");
  const own = g.turn === g.color;
  const status = g.error
    ? "Engine stopped"
    : !playing
      ? outcome(g)
      : !connected
        ? "Reconnecting…"
        : ply !== n
          ? "Viewing history"
          : own
            ? g.check
              ? "You are in check"
              : "Your move"
            : "Stockfish is thinking…";
  return (
    <section className="card live">
      <div className="row">
        <h2>{status}</h2>
        <small>{playing ? timeName(g.base, g.inc) : g.result}</small>
      </div>
      {g.reason && <p className="reason">{g.reason}</p>}
      {g.error && (
        <div className="error">
          {g.error} <button onClick={() => act("retry")}>Retry</button>
        </div>
      )}
      {!playing && g.review === "pending" && <p>Analyzing the game…</p>}
      {!playing && g.review === "complete" && n > 0 && (
        <Graph g={g} jump={jump} />
      )}
      <div className="row moveHead">
        <b>Moves</b>
        <a href={"/api/games/" + g.id + "/pgn"} download>
          <Download size={15} /> PGN
        </a>
      </div>
      <div className="moves">
        {!n && <p>Moves will appear here.</p>}
        {Array.from({ length: Math.ceil((n + skip) / 2) }, (_, k) => (
          <div key={k}>
            <span>{Number(first[5]) + k}.</span>
            {[0, 1].map((j) => {
              const index = k * 2 + j - skip,
                m = g.moves[index];
              return m ? (
                <button
                  key={j}
                  ref={ply === index + 1 ? active : null}
                  aria-pressed={ply === index + 1}
                  title={m.loss !== undefined ? m.loss + " cp loss" : m.san}
                  onClick={() => jump(index + 1)}
                >
                  {m.san}
                  {m.label && m.label !== "Good" && <small>{m.label}</small>}
                </button>
              ) : (
                <span key={j} />
              );
            })}
          </div>
        ))}
      </div>
      <div className="seek">
        {[ChevronsLeft, ChevronLeft, ChevronRight, ChevronsRight].map(
          (Icon, i) => (
            <button
              key={i}
              title={["First", "Previous", "Next", "Latest"][i]}
              disabled={i < 2 ? ply === 0 : ply === n}
              onClick={() => jump([0, ply - 1, ply + 1, n][i])}
            >
              <Icon size={20} />
            </button>
          ),
        )}
      </div>
      {playing ? (
        <>
          {(g.claim || g.intended.length > 0) && (
            <button onClick={() => act("claim", g.intended[0])}>
              Claim draw {g.intended[0] ? "with " + g.intended[0] : ""}
            </button>
          )}
          {confirm ? (
            <div className="dual">
              <button onClick={() => setConfirm("")}>Cancel</button>
              <button
                className="danger"
                onClick={() => {
                  act(confirm);
                  setConfirm("");
                }}
              >
                {confirm === "resign" ? "Resign game" : "Offer draw"}
              </button>
            </div>
          ) : (
            <div className="actions">
              {g.takebacks && (
                <button
                  title="Take back your last move"
                  disabled={n < (own ? 2 : 1)}
                  onClick={() => act("takeback")}
                >
                  <Undo2 size={17} />
                  Undo
                </button>
              )}
              <button
                disabled={!own || !!g.reason || !!g.error}
                onClick={() => setConfirm("offer")}
              >
                <Handshake size={17} />
                Draw
              </button>
              <button onClick={() => setConfirm("resign")}>
                <Flag size={16} />
                Resign
              </button>
            </div>
          )}
        </>
      ) : (
        <button className="primary" onClick={again}>
          New game
        </button>
      )}
      <small className="note">
        Stockfish 19 · Adaptive profile v{g.profile_version}
      </small>
    </section>
  );
}
