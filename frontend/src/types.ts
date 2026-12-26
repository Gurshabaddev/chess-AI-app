export const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
export type Color = "white" | "black";
export type Config = {
  base: number;
  inc: number;
  color: Color | "random";
  fen: string;
  takebacks: boolean;
};
export type Move = {
  uci: string;
  san: string;
  fen: string;
  white: number;
  black: number;
  cp?: number;
  label?: string;
  loss?: number;
  seconds?: number;
  insight?: {
    best: string;
    pv: string[];
    line: string;
    depth: number | null;
    decision?: {
      gap: number;
      top: string;
      signal: { key: string; n?: number; errors?: number; points?: number };
    };
  } | null;
};
export type Exercise = {
  number: number;
  legal: string[];
  frames: { fen: string; check: string | null; san?: string; uci?: string }[];
};
export type Summary = {
  id: number;
  practice?: number;
  started: number;
  color: Color;
  base: number;
  inc: number;
  result: string;
  reason: string;
  review: string;
  revision: number;
};
export type Game = Summary & {
  fen: string;
  initial: string;
  moves: Move[];
  check: string | null;
  turn: Color;
  white: number;
  black: number;
  legal: string[];
  premoves: string[];
  claim: boolean;
  intended: string[];
  takebacks: boolean;
  error: string;
  accuracy: number | null;
  initial_cp: number | null;
  model: string;
  profile_version: number;
};
export type Profile = {
  games: number;
  wins: number;
  losses: number;
  draws: number;
  rating: number;
  confidence: number;
  moves: number;
  seconds: number;
  version: number;
  model: string;
  habits: Record<string, number>;
  contexts: Record<
    string,
    { n: number; seconds: number; errors: number; blunders: number }
  >;
  results: Record<string, { n: number; points: number }>;
};
export async function api<T>(url: string, body?: unknown): Promise<T> {
  const r = await fetch(
    "/api/" + url,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const data = await r.json();
  if (!r.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Please check your input.",
    );
  return data;
}
export const other = (color: Color) => (color === "white" ? "black" : "white");
export function yours(move: Move, color: Color) {
  return move.fen.includes(color === "white" ? " b " : " w ");
}
export function practiceMoves(g: Game) {
  return g.moves
    .flatMap((m, i) =>
      yours(m, g.color) &&
      m.insight &&
      m.insight.pv[0] !== m.uci &&
      (m.loss ?? 0) >= 35
        ? [i + 1]
        : [],
    )
    .sort((a, b) => (g.moves[b - 1].loss ?? 0) - (g.moves[a - 1].loss ?? 0));
}
export function moveName(g: Game, n: number) {
  const parts = g.initial.split(" ");
  const offset = n - 1 + (parts[1] === "b" ? 1 : 0);
  return (
    Number(parts[5]) +
    Math.floor(offset / 2) +
    (offset % 2 ? "... " : ". ") +
    g.moves[n - 1].san
  );
}
export function outcome(g: Summary) {
  if (g.result === "*") return "In progress";
  if (g.result === "1/2-1/2") return "Draw";
  return (g.result === "1-0") === (g.color === "white")
    ? "You won"
    : "Stockfish won";
}
export function clock(t: number) {
  const n = Math.ceil(Math.max(t, 0));
  return [Math.floor(n / 60), n % 60]
    .map((x) => String(x).padStart(2, "0"))
    .join(":");
}
export const timeName = (base: number, inc: number) =>
  base
    ? (base % 60 ? clock(base) : base / 60 + " min") +
      (inc ? " + " + inc + "s" : "")
    : "Untimed";
