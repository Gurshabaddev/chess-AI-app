import { useState, useRef, useEffect } from "react";
import { Bot, UserRound, Clock3, Infinity as Infinite } from "lucide-react";
import { Color, Move, clock, other } from "./types";
import { Piece } from "./Piece";
const names: Record<string, string> = {
  k: "king",
  q: "queen",
  r: "rook",
  b: "bishop",
  n: "knight",
  p: "pawn",
};
function parse(fen: string) {
  const pieces: Record<string, string> = {};
  fen
    .split(" ")[0]
    .split("/")
    .forEach((row, i) => {
      let f = 0;
      for (const c of row)
        if (+c) f += +c;
        else pieces["abcdefgh"[f++] + (8 - i)] = c;
    });
  return pieces;
}
const colorOf = (p: string): Color =>
  p.toUpperCase() === p ? "white" : "black";
export function Player({
  side,
  human,
  time,
  active,
  name,
  fen,
  initial,
  moves,
}: {
  side: Color;
  human: Color;
  time: number | null;
  active: boolean;
  name: string;
  fen: string;
  initial: string;
  moves: Move[];
}) {
  const value: Record<string, number> = { p: 1, b: 3, n: 3, r: 5, q: 9, k: 0 };
  const diff = Object.values(parse(fen)).reduce(
    (s, p) => s + value[p.toLowerCase()] * (colorOf(p) === side ? 1 : -1),
    0,
  );
  const taken: string[] = [];
  moves.forEach((m, i) => {
    if (!m.san.includes("x")) return;
    const prev = parse(i ? moves[i - 1].fen : initial);
    const captured =
      prev[m.uci.slice(2, 4)] || (prev[m.uci.slice(0, 2)] === "P" ? "p" : "P");
    if (colorOf(captured) === other(side)) taken.push(captured);
  });
  const you = human === side;
  return (
    <div className="player">
      <span className={"avatar " + (you ? "" : "bot")}>
        {you ? <UserRound /> : <Bot />}
      </span>
      <div className="playerInfo">
        <strong>{you ? name || "You" : "Stockfish 19"}</strong>
        {taken.length > 0 || diff > 0 ? (
          <div className="taken">
            {taken.map((p, i) => (
              <Piece p={p} key={i} />
            ))}
            {diff > 0 && " +" + diff}
          </div>
        ) : (
          <small>
            {you
              ? side === "white"
                ? "White"
                : "Black"
              : "Adaptive · Full strength"}
          </small>
        )}
      </div>
      <div
        className={
          "clock " +
          (active ? "on " : "") +
          (time !== null && time <= 15 ? "low" : "")
        }
      >
        <Clock3 size={17} />
        {time === null ? <Infinite /> : clock(time)}
      </div>
    </div>
  );
}

type Props = {
  fen: string;
  bottom: Color;
  legal: string[];
  last?: string;
  hint?: string;
  queued?: string;
  check?: string | null;
  send: (move: string) => void;
  preview: () => void;
};
export function Board({
  fen,
  bottom,
  legal,
  last,
  hint,
  queued,
  check,
  send,
  preview,
}: Props) {
  const [from, select] = useState(""),
    [promote, setPromotion] = useState("");
  const [ghost, setGhost] = useState<{ x: number; y: number; p: string }>();
  const start = useRef<{
    s: string;
    x: number;
    y: number;
    drag: boolean;
  } | null>(null);
  useEffect(() => {
    select("");
    setPromotion("");
    setGhost(undefined);
    start.current = null;
  }, [fen, bottom]);
  const pos = parse(fen);
  const squares = Array.from(
    { length: 64 },
    (_, i) => "abcdefgh"[i % 8] + (8 - Math.floor(i / 8)),
  );
  if (bottom === "black") squares.reverse();
  function tryMove(src: string, dest: string) {
    const choices = legal.filter((m) => m.startsWith(src + dest));
    select("");
    if (choices.length > 1) setPromotion(src + dest);
    else if (choices.length === 1) send(choices[0]);
  }
  function tap(s: string) {
    if (!legal.length) {
      preview();
      return;
    }
    if (s === from) select("");
    else if (legal.some((m) => m.startsWith(s))) select(s);
    else if (from) tryMove(from, s);
  }
  return (
    <div className="board" aria-label="Chessboard">
      {squares.map((s, i) => {
        const p = pos[s],
          rank = Math.floor(i / 8);
        const target = from && legal.some((m) => m.startsWith(from + s));
        const cls = [
          "square",
          (rank + i) % 2 ? "dark" : "light",
          last?.slice(0, 2) === s || last?.slice(2, 4) === s ? "last" : "",
          check === s ? "check" : "",
          hint === s ? "hint" : "",
          queued?.slice(0, 2) === s || queued?.slice(2, 4) === s
            ? "queued"
            : "",
          from === s ? "selected" : "",
          target ? (p ? "capture" : "target") : "",
        ].join(" ");
        return (
          <button
            key={s}
            className={cls}
            data-sq={s}
            aria-label={
              s + (p ? " " + colorOf(p) + " " + names[p.toLowerCase()] : "")
            }
            onPointerDown={(e) => {
              if (e.button !== 0 || !legal.some((m) => m.startsWith(s))) return;
              e.currentTarget.setPointerCapture(e.pointerId);
              start.current = { s, x: e.clientX, y: e.clientY, drag: false };
            }}
            onPointerMove={(e) => {
              const current = start.current;
              if (!current || current.s !== s || !e.buttons) return;
              if (
                Math.hypot(e.clientX - current.x, e.clientY - current.y) > 5
              ) {
                current.drag = true;
                select(s);
                setGhost({ x: e.clientX, y: e.clientY, p });
              }
            }}
            onPointerCancel={() => {
              start.current = null;
              setGhost(undefined);
              select("");
            }}
            onPointerUp={(e) => {
              const current = start.current;
              start.current = null;
              setGhost(undefined);
              if (current?.drag) {
                const dest = document
                  .elementFromPoint(e.clientX, e.clientY)
                  ?.closest("button")?.dataset.sq;
                if (dest) tryMove(current.s, dest);
                else select("");
              } else if (e.button === 0) tap(s);
            }}
            onClick={(e) => {
              if (e.detail === 0) tap(s);
            }}
          >
            {i % 8 === 0 && <span className="rank">{s[1]}</span>}
            {i >= 56 && <span className="file">{s[0]}</span>}
            {p && (!ghost || from !== s) && <Piece p={p} />}
          </button>
        );
      })}
      {ghost && (
        <div className="ghost" style={{ left: ghost.x, top: ghost.y }}>
          <Piece p={ghost.p} />
        </div>
      )}
      {promote && (
        <div className="promote">
          <div className="card">
            <h3>Promote pawn</h3>
            {["q", "r", "b", "n"].map((p) => (
              <button
                key={p}
                aria-label={names[p]}
                onClick={() => {
                  send(promote + p);
                  setPromotion("");
                }}
              >
                <Piece
                  p={pos[promote.slice(0, 2)] === "P" ? p.toUpperCase() : p}
                />
              </button>
            ))}
            <button onClick={() => setPromotion("")}>Cancel</button>
          </div>
        </div>
      )}
    </div>
  );
}
