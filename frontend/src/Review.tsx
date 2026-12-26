import { useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Crosshair,
  Lightbulb,
  RotateCcw,
} from "lucide-react";
import { Exercise, Game, Move, moveName, practiceMoves, yours } from "./types";

export type Drill = Exercise & {
  index: number;
  hint: boolean;
  result: "" | "wrong" | "solved" | "shown";
};

function score(cp: number) {
  if (Math.abs(cp) >= 9000) {
    const moves = 10000 - Math.abs(cp);
    return (
      (cp > 0 ? "White" : "Black") + (moves ? " mates in " + moves : " mates")
    );
  }
  return (cp > 0 ? "+" : "") + (cp / 100).toFixed(2);
}
function Decision({ move }: { move: Move }) {
  const d = move.insight?.decision;
  if (!d) return null;
  const s = d.signal;
  return (
    <p className="decision">
      {s.key === "book" ? "Opening book" : "Adaptive choice"} · {move.san} tied{" "}
      {d.top} in the live search.
      {s.errors !== undefined && (
        <>
          {" "}
          You made errors in {s.errors} of {s.n} positions tagged “{s.key}”.
        </>
      )}
      {s.points !== undefined && (
        <>
          {" "}
          Your score for “{s.key}” was {s.points}/{s.n}.
        </>
      )}
    </p>
  );
}

export function Review({
  g,
  ply,
  jump,
  practice,
  addTips,
}: {
  g: Game;
  ply: number;
  jump: (i: number) => void;
  practice: (n: number) => void;
  addTips: () => void;
}) {
  const [revealed, reveal] = useState(false);
  const values = [g.initial_cp ?? 0, ...g.moves.map((m) => m.cp ?? 0)];
  const n = g.moves.length,
    m = g.moves[ply - 1],
    tip = m?.insight;
  const x = (i: number) => 6 + (i * 308) / n,
    y = (i: number) => 35 - 30 * Math.tanh(values[i] / 350);
  const xy = values.map((_, i) => [x(i), y(i)].join(",")).join(" ");
  const missed = practiceMoves(g);
  const canTry = tip && yours(m, g.color) && m.uci !== tip.pv[0];
  const adjustments = g.moves.flatMap((move, i) =>
    move.insight?.decision ? [i + 1] : [],
  );
  const nextChoice = adjustments.find((i) => i > ply) ?? adjustments[0];
  return (
    <div className="graph">
      <div className="row">
        <b>Your accuracy {g.accuracy === null ? "—" : g.accuracy + "%"}</b>
        <small className="eval" title="White’s perspective">
          {score(values[ply])}
        </small>
      </div>
      <svg
        aria-label="Evaluation by move. Above center favors White. Orange dots mark moves to practice."
        viewBox="0 0 320 70"
        onClick={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          const i = Math.round(
            ((((e.clientX - r.left) / r.width) * 320 - 6) / 308) * n,
          );
          jump(Math.max(0, Math.min(n, i)));
        }}
      >
        <rect width="320" height="70" fill="#34463f" />
        <polygon
          points={"0,70 0," + y(0) + " " + xy + " 320," + y(n) + " 320,70"}
          fill="#edf0e9"
        />
        <path d="M0 35H320" stroke="#85958c" strokeDasharray="4 3" />
        <polyline fill="none" stroke="#65bd93" strokeWidth="2" points={xy} />
        {missed.map((i) => (
          <circle
            key={i}
            cx={x(i)}
            cy={y(i)}
            r="3.3"
            stroke="#442114"
            fill="#ffad66"
          >
            <title>{moveName(g, i)}</title>
          </circle>
        ))}
        <line
          x1={x(ply)}
          x2={x(ply)}
          y1="0"
          y2="70"
          stroke="#659b82"
          strokeWidth="1.8"
        />
        <circle
          cx={x(ply)}
          cy={y(ply)}
          r="4"
          fill="#145538"
          stroke="white"
          strokeWidth="1.8"
        />
      </svg>
      <div className="row graphCaption">
        <small>Above center favors White</small>
        {adjustments.length > 0 && (
          <button className="textLink" onClick={() => jump(nextChoice)}>
            Adaptive moves ({adjustments.length})
          </button>
        )}
      </div>
      {m && tip ? (
        <div className="moveCard">
          <div className="row">
            <b>{moveName(g, ply)}</b>
            <small>{m.seconds?.toFixed(1)}s</small>
            <strong className={(m.loss ?? 0) >= 35 ? "warn" : "ok"}>
              {m.label}
            </strong>
          </div>
          <Decision move={m} />
          {tip.pv[0] !== m.uci ? (
            <div className="row">
              {canTry && !revealed ? (
                <button className="textLink" onClick={() => reveal(true)}>
                  Show best move
                </button>
              ) : (
                <span>
                  Stockfish preferred <b>{tip.best}</b>
                </span>
              )}
              {canTry && (
                <button className="textLink" onClick={() => practice(ply)}>
                  Try again <ArrowRight size={14} />
                </button>
              )}
            </div>
          ) : (
            <span>Stockfish’s first choice</span>
          )}
          {(!canTry || revealed) && (
            <small className="line" title={"Search depth " + tip.depth}>
              {tip.line}
            </small>
          )}
        </div>
      ) : !g.moves[0].insight ? (
        <button className="textLink" onClick={addTips}>
          Generate move suggestions
        </button>
      ) : (
        <small>Starting position</small>
      )}
      {missed.length > 0 && (
        <button className="practiceBtn" onClick={() => practice(missed[0])}>
          <Crosshair size={16} />
          Practice{" "}
          {missed.length === 1
            ? "1 missed move"
            : missed.length + " missed moves"}
        </button>
      )}
    </div>
  );
}

type DrillProps = {
  g: Game;
  drill: Drill;
  update: (d: Drill) => void;
  practice: (n: number) => void;
  exit: () => void;
};
export function PracticePanel({
  g,
  drill: d,
  update,
  practice,
  exit,
}: DrillProps) {
  const missed = practiceMoves(g);
  const pos = missed.indexOf(d.number),
    next = missed[pos + 1];
  const move = g.moves[d.number - 1];
  const revealed = d.result === "solved" || d.result === "shown";
  const step = (index: number) => update({ ...d, index });
  return (
    <section className="card training">
      <div className="row">
        <button className="textLink" onClick={exit}>
          <ArrowLeft size={15} />
          Back to review
        </button>
        {pos >= 0 && (
          <small>
            {pos + 1} of {missed.length}
          </small>
        )}
      </div>
      <div>
        <h2>
          {revealed
            ? d.result === "solved"
              ? "You found it"
              : "Stockfish’s line"
            : g.color === "white"
              ? "White to move"
              : "Black to move"}
        </h2>
        <p>
          You played <b>{moveName(g, d.number)}</b>.{" "}
          {revealed
            ? "Step through the suggested continuation."
            : "Find Stockfish’s first choice on the board."}
        </p>
      </div>
      <div aria-live="polite">
        {revealed ? (
          <>
            <div className="row">
              <strong className="ok">
                <CheckCircle2 size={17} /> {d.frames[1].san}
              </strong>
              <small>Depth {move.insight?.depth}</small>
            </div>
            <div className="variation">
              {d.frames.slice(1).map((frame, i) => (
                <button
                  key={i}
                  aria-pressed={d.index === i + 1}
                  onClick={() => step(i + 1)}
                >
                  {frame.san}
                </button>
              ))}
            </div>
            <div className="seek">
              <button
                aria-label="Previous position"
                disabled={d.index === 0}
                onClick={() => step(d.index - 1)}
              >
                <ChevronLeft />
              </button>
              <small>
                {d.index} / {d.frames.length - 1}
              </small>
              <button
                aria-label="Next position"
                disabled={d.index === d.frames.length - 1}
                onClick={() => step(d.index + 1)}
              >
                <ChevronRight />
              </button>
            </div>
          </>
        ) : (
          <>
            {d.result === "wrong" && (
              <p className="warn">
                Legal move. Stockfish chose another one. Try again.
              </p>
            )}
            {d.hint && (
              <p>
                Move the piece on <b>{d.frames[1].uci?.slice(0, 2)}</b>.
              </p>
            )}
            <div className="dual">
              <button onClick={() => update({ ...d, hint: !d.hint })}>
                <Lightbulb size={16} />
                {d.hint ? "Hide hint" : "Hint"}
              </button>
              <button
                onClick={() => update({ ...d, index: 1, result: "shown" })}
              >
                Show line
              </button>
            </div>
          </>
        )}
      </div>
      {revealed && (
        <div className="dual">
          <button
            onClick={() => update({ ...d, hint: false, result: "", index: 0 })}
          >
            <RotateCcw size={15} />
            Retry
          </button>
          <button
            className="primary"
            onClick={() => (next ? practice(next) : exit())}
          >
            {next ? "Next move" : "Finish"}
            <ArrowRight size={17} />
          </button>
        </div>
      )}
      <small>Practice leaves the result, clocks and profile unchanged.</small>
    </section>
  );
}
