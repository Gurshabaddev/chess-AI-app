import { useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  CircleHelp,
  History as HistoryIcon,
  ChartNoAxesColumn,
  Grid2X2,
  Volume2,
  VolumeX,
  ArrowDownUp,
  Copy,
  LogOut,
  LogIn,
  Moon,
  Sun,
  Bookmark,
} from "lucide-react";
import { Board, Player } from "./Board";
import { Piece } from "./Piece";
import {
  Config,
  Game,
  START,
  Summary,
  api,
  other,
  Exercise,
  practiceMoves,
} from "./types";
import { Drill, PracticePanel } from "./Review";
import { Account, Learning, History, About } from "./Pages";
import { Live, NewGame } from "./Panels";
import "./style.css";
import "./improvements.css";

let audio: AudioContext | undefined;
function ping() {
  if (!audio) return;
  const o = audio.createOscillator(),
    v = audio.createGain(),
    t = audio.currentTime;
  o.type = "triangle";
  o.frequency.setValueAtTime(460, t);
  o.frequency.exponentialRampToValueAtTime(145, t + 0.09);
  v.gain.setValueAtTime(0.22, t);
  v.gain.exponentialRampToValueAtTime(0.002, t + 0.11);
  o.connect(v);
  v.connect(audio.destination);
  o.start();
  o.stop(t + 0.12);
}
const nav = [
  ["Play", Grid2X2],
  ["Games", HistoryIcon],
  ["Profile", ChartNoAxesColumn],
  ["How it works", CircleHelp],
] as const;
type Page = (typeof nav)[number][0];
type Me = { name: string; limit: number; guest: boolean };
function App() {
  const [me, user] = useState<Me>(),
    [page, show] = useState<Page>("Play"),
    [auth, ask] = useState<"begin" | "login" | "save" | Page>();
  const [dark, theme] = useState(localStorage.theme === "dark");
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.theme = dark ? "dark" : "light";
  }, [dark]);
  const [g, set] = useState<Game>(),
    [cfg, change] = useState<Config>({
      color: "white",
      base: 600,
      inc: 0,
      takebacks: false,
      fen: "",
    });
  const [sound, mute] = useState(localStorage.sound !== "off"),
    [flip, rotate] = useState(false),
    [cursor, go] = useState<number>();
  const [busy, wait] = useState(true),
    [message, notify] = useState(""),
    [connected, online] = useState(false),
    [active, count] = useState(0);
  const ws = useRef<WebSocket | null>(null);
  const [drill, update] = useState<Drill>();
  const request = useRef(0);
  const frame = drill?.frames[drill.index];
  const solving = drill && (drill.result === "" || drill.result === "wrong");
  const arena = useRef<HTMLDivElement>(null);
  function endDrill() {
    request.current++;
    update(undefined);
  }
  async function practice(number: number, game = g) {
    if (!game) return;
    const pending = ++request.current;
    try {
      const exercise = await api<Exercise>(
        "games/" + game.id + "/practice/" + number,
      );
      if (request.current !== pending) return;
      go(number);
      update({ ...exercise, index: 0, hint: false, result: "" });
      if (window.innerWidth <= 850)
        arena.current?.scrollIntoView({ block: "start" });
    } catch (e) {
      notify((e as Error).message);
    }
  }
  function answer(uci: string) {
    if (!drill || !solving) return;
    if (uci === drill.frames[1].uci) {
      update({ ...drill, result: "solved", index: 1 });
      if (sound) ping();
    } else update({ ...drill, result: "wrong" });
  }
  const last = useRef("");
  const n = g?.moves.length ?? 0,
    ply = Math.min(cursor ?? n, n),
    moves = g?.moves.slice(0, drill ? drill.number - 1 : ply) ?? [],
    m = moves.at(-1);
  const playing = g?.result === "*",
    fen = frame?.fen || m?.fen || g?.initial || START,
    human = g?.color || (cfg.color === "black" ? "black" : "white");
  const bottom = flip ? other(human) : human;
  const gameId = g?.id;
  const [premove, enable] = useState(false);
  const [queued, queue] = useState<{
    uci: string;
    revision: number;
    count: number;
  }>();
  const preview = !!(
    playing &&
    premove &&
    g.turn !== human &&
    connected &&
    ply === n
  );
  useEffect(() => {
    if (!queued) return;
    if (
      !playing ||
      !g ||
      !connected ||
      page !== "Play" ||
      ply !== n ||
      g.error
    ) {
      queue(undefined);
      return;
    }
    if (g.revision === queued.revision) return;
    queue(undefined);
    if (
      g.revision === queued.revision + 1 &&
      n === queued.count + 1 &&
      g.legal.includes(queued.uci)
    )
      act("move", queued.uci);
    else notify("Pre-move canceled.");
  }, [queued, g?.revision, connected, page, ply, playing]);
  function present(data?: Game) {
    endDrill();
    queue(undefined);
    set(data);
    go(undefined);
    show("Play");
    rotate(false);
    notify("");
  }
  async function open(id: number, train = false) {
    try {
      const game = await api<Game>("games/" + id);
      present(game);
      if (train) {
        const first = practiceMoves(game)[0];
        if (first) await practice(first, game);
      }
    } catch (e) {
      notify((e as Error).message);
    }
  }
  async function begin() {
    if (!me) {
      ask("begin");
      return;
    }
    await start();
  }
  async function start() {
    wait(true);
    try {
      const data = await api<Game>("games", cfg);
      present(data);
      if (data.result === "*") count((a) => a + 1);
    } catch (e) {
      notify((e as Error).message);
    } finally {
      wait(false);
    }
  }
  async function load(next?: typeof auth) {
    const info = await api<Me>("me");
    user(info);
    ask(undefined);
    if (next === "save") {
      notify("Account saved. Your games and profile are linked.");
      return;
    }
    const games = await api<Summary[]>("games"),
      running = games.filter((g) => g.result === "*");
    count(running.length);
    if (running.length) await open(running[0].id);
    else if (next === "begin") await start();
    else if (games[0] && !next) await open(games[0].id);
    if (next === "Profile" || next === "Games") show(next);
  }
  useEffect(() => {
    load()
      .catch((e) => {
        if (!e.message.includes("Sign in")) notify(e.message);
      })
      .finally(() => wait(false));
  }, []);
  useEffect(() => {
    if (!message) return;
    const timer = setTimeout(() => notify(""), 5000);
    return () => clearTimeout(timer);
  }, [message]);
  useEffect(() => {
    if (!gameId || (!playing && g?.review !== "pending")) return;
    let closed = false,
      timer: number;
    function connect() {
      const socket = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          "/api/live/" +
          gameId,
      );
      ws.current = socket;
      socket.onopen = () => {
        if (!closed) online(true);
      };
      socket.onmessage = (e) => {
        if (closed) return;
        const d = JSON.parse(e.data);
        if (d.message) {
          notify(d.message);
          return;
        }
        set((old) =>
          old && d.id === old.id && d.revision >= old.revision
            ? { ...old, ...d }
            : old,
        );
      };
      socket.onclose = (e) => {
        if (closed) return;
        online(false);
        if (e.code === 1008) {
          api("me")
            .then(() => {
              timer = window.setTimeout(connect, 5000);
            })
            .catch(() => {
              user(undefined);
              present();
              ask("login");
            });
          return;
        }
        timer = window.setTimeout(connect, 1100);
      };
    }
    connect();
    return () => {
      closed = true;
      clearTimeout(timer);
      ws.current?.close();
      ws.current = null;
      online(false);
    };
  }, [gameId, playing, g?.review, me?.guest]);
  useEffect(() => {
    if (g && !playing)
      api<Summary[]>("games")
        .then((list) => count(list.filter((x) => x.result === "*").length))
        .catch(() => {});
  }, [gameId, playing]);
  useEffect(() => {
    const id = gameId + "-" + n;
    if (last.current && id !== last.current && sound && g && n > 0) ping();
    last.current = id;
  }, [gameId, n]);
  function navigate(p: Page) {
    if (p !== "Play") endDrill();
    if ((p === "Profile" || p === "Games") && !me) {
      ask(p);
      return;
    }
    show(p);
  }
  function act(action: string, uci = "") {
    if (!g) return;
    queue(undefined);
    const data = { action, uci, revision: g.revision };
    go(undefined);
    if (ws.current?.readyState === 1) ws.current.send(JSON.stringify(data));
    else
      api<Game>("games/" + g.id, data)
        .then(set)
        .catch((e) => notify(e.message));
  }
  function jump(i: number) {
    go(i === n ? undefined : i);
  }
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (auth || page !== "Play" || !g) return;
      if (drill) {
        if (e.key === "Escape") endDrill();
        if (!solving && e.key === "ArrowLeft")
          update({ ...drill, index: Math.max(0, drill.index - 1) });
        if (!solving && e.key === "ArrowRight")
          update({
            ...drill,
            index: Math.min(drill.frames.length - 1, drill.index + 1),
          });
        return;
      }
      if (e.key === "ArrowLeft") jump(Math.max(0, ply - 1));
      if (e.key === "ArrowRight") jump(Math.min(n, ply + 1));
      if (e.key === "Home" || e.key === "End") {
        e.preventDefault();
        jump(e.key === "Home" ? 0 : n);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });
  function player(side: "white" | "black") {
    const time =
      g?.base === 0 || (!g && !cfg.base)
        ? null
        : g
          ? ply === n
            ? g[side]
            : (m?.[side] ?? g.base)
          : cfg.base;
    return (
      <Player
        side={side}
        human={human}
        time={drill ? null : time}
        active={playing && ply === n && g.turn === side && !g.error}
        name={me?.name || ""}
        fen={fen}
        initial={g?.initial || START}
        moves={
          drill
            ? [
                ...moves,
                ...drill.frames.slice(1, drill.index + 1).map((f) => ({
                  fen: f.fen,
                  san: f.san!,
                  uci: f.uci!,
                  white: 0,
                  black: 0,
                })),
              ]
            : moves
        }
      />
    );
  }
  function unlock() {
    if (!window.AudioContext) return;
    audio ??= new AudioContext();
    if (audio.state === "suspended") void audio.resume();
  }
  const again = () => {
    if (active >= (me?.limit || 1)) {
      show("Games");
      return;
    }
    present();
    change({ ...cfg, fen: "" });
  };
  return (
    <div onPointerDown={unlock}>
      <header>
        <div className="bar">
          <button className="brand" onClick={() => show("Play")}>
            <span>
              <Piece p="N" />
            </span>
            REAL AI Chess
          </button>
          <nav>
            {nav.map(([label, Icon]) => (
              <button
                key={label}
                className={page === label ? "current" : ""}
                onClick={() => navigate(label)}
              >
                <Icon size={17} />
                {label}
              </button>
            ))}
          </nav>
          <div className="accountTools">
            <button
              className="theme"
              aria-label={dark ? "Light mode" : "Dark mode"}
              title={dark ? "Light mode" : "Dark mode"}
              onClick={() => theme(!dark)}
            >
              {dark ? <Sun size={19} /> : <Moon size={18} />}
            </button>
            {me?.guest && (
              <button className="saveGuest" onClick={() => ask("save")}>
                <Bookmark size={15} />
                Save account
              </button>
            )}
            {me ? (
              <button
                className="account"
                title="Sign out"
                aria-label="Sign out"
                onClick={async () => {
                  if (
                    me.guest &&
                    !window.confirm(
                      "Sign out and lose access to your guest games? Choose Cancel, then Save account to keep them.",
                    )
                  )
                    return;
                  await api("logout", {});
                  location.reload();
                }}
              >
                {!me.guest && <span>{me.name}</span>}
                <LogOut size={16} />
              </button>
            ) : (
              <button className="account" onClick={() => ask("login")}>
                <LogIn size={17} />
                Sign in
              </button>
            )}
          </div>
        </div>
      </header>
      {message && (
        <div role="alert" className="toast" onClick={() => notify("")}>
          {message}
        </div>
      )}
      {page === "Play" ? (
        <main>
          <div className="arena" ref={arena}>
            {player(other(bottom))}
            <Board
              fen={fen}
              bottom={bottom}
              key={drill ? "practice" + drill.number : "game" + gameId}
              legal={
                drill
                  ? solving
                    ? drill.legal
                    : []
                  : preview
                    ? g.premoves
                    : ply === n
                      ? g?.legal || []
                      : []
              }
              last={drill ? frame?.uci : m?.uci}
              hint={
                solving && drill?.hint
                  ? drill.frames[1].uci?.slice(0, 2)
                  : undefined
              }
              queued={queued?.uci}
              check={frame ? frame.check : ply === n ? g?.check : null}
              send={(uci) =>
                drill
                  ? answer(uci)
                  : preview
                    ? queue({ uci, revision: g.revision, count: n })
                    : act("move", uci)
              }
              preview={() => {
                if (drill) return;
                if (!g) notify("Choose your settings and start a game first.");
                else if (ply !== n)
                  notify("Return to the latest move to play.");
              }}
            />
            {player(bottom)}
          </div>
          <aside>
            {drill && g ? (
              <PracticePanel
                drill={drill}
                g={g}
                update={update}
                practice={practice}
                exit={endDrill}
              />
            ) : g ? (
              <Live
                practice={practice}
                key={g.id}
                g={g}
                connected={connected}
                ply={ply}
                jump={jump}
                act={act}
                again={again}
              />
            ) : (
              <NewGame cfg={cfg} change={change} begin={begin} busy={busy} />
            )}
            <div className="tools">
              <button title="Flip board" onClick={() => rotate(!flip)}>
                <ArrowDownUp />
                Flip board
              </button>
              <button
                onClick={() => {
                  mute(!sound);
                  localStorage.sound = sound ? "off" : "on";
                  if (!sound) ping();
                }}
              >
                {sound ? <Volume2 /> : <VolumeX />}Sound {sound ? "on" : "off"}
              </button>
              <button
                onClick={async () => {
                  try {
                    await navigator.clipboard.writeText(fen);
                    notify("FEN copied");
                  } catch {
                    window.prompt("Position FEN", fen);
                  }
                }}
              >
                <Copy />
                Copy FEN
              </button>
            </div>
            {playing && (
              <div className="pre">
                <label className="toggle">
                  <input
                    type="checkbox"
                    checked={premove}
                    onChange={(e) => {
                      enable(e.target.checked);
                      queue(undefined);
                    }}
                  />{" "}
                  Pre-moves
                </label>
                {queued && (
                  <button onClick={() => queue(undefined)}>
                    Cancel {queued.uci}
                  </button>
                )}
              </div>
            )}
          </aside>
        </main>
      ) : page === "How it works" ? (
        <About />
      ) : page === "Games" ? (
        <History
          error={notify}
          open={open}
          add={active < (me?.limit || 1) ? again : null}
        />
      ) : (
        <Learning key={g?.review} error={notify} />
      )}
      {auth && (
        <Account
          close={() => ask(undefined)}
          done={() => load(auth)}
          register={auth === "begin" || auth === "save"}
          saving={auth === "save"}
          guest={
            auth === "begin"
              ? async () => {
                  await api("guest", {});
                  await load("begin");
                }
              : undefined
          }
        />
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
