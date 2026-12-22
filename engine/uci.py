"""Offline UCI adapter. One engine instance per worker job, one job per game."""

import os
import shutil
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import chess.engine
import chess.polyglot

ROOT = Path(__file__).resolve().parent
TIME = float(os.getenv("MOVE_SECONDS", "1.5"))
DEPTH = int(os.getenv("MOVE_DEPTH", "0"))
PV = max(1, int(os.getenv("MULTIPV", "3")))
OPTIONS = {
    "Threads": int(os.getenv("ENGINE_THREADS", min(4, os.cpu_count() or 1))),
    "Hash": int(os.getenv("ENGINE_HASH", "128")),
    "Skill Level": 20,
    "UCI_LimitStrength": False,
}
if os.getenv("SYZYGY_PATH"):
    OPTIONS["SyzygyPath"] = os.environ["SYZYGY_PATH"]


def executable():
    return (
        os.getenv("STOCKFISH_PATH")
        or next((str(p) for p in (ROOT / "stockfish").glob("stockfish*.exe")), None)
        or shutil.which("stockfish")
        or "stockfish"
    )


def book_moves(board):
    path = os.getenv("OPENING_BOOK")
    if not path:
        return []
    with chess.polyglot.open_reader(path) as reader:
        return [entry.move for entry in reader.find_all(board)]


@contextmanager
def process(options=OPTIONS):
    engine = chess.engine.SimpleEngine.popen_uci(executable(), timeout=10)
    try:
        engine.configure(options)
        yield engine
    finally:
        engine.close()
        # Wait for termination before allowing a replacement.
        engine.returncode.result(timeout=5)


def analyse(engine, board, limit, pv=PV):
    values = engine.analyse(board, limit, multipv=pv)
    lines = [
        dict(
            uci=line["pv"][0].uci(),
            score=line["score"].relative.score(mate_score=10000),
            depth=line.get("depth"),
        )
        for line in values
        if line.get("pv")
    ]
    if not lines:
        raise chess.engine.EngineError("No move returned")
    return lines


def budget(remaining):
    seconds = TIME if remaining is None else min(TIME, max(0.03, remaining / 22))
    if DEPTH and remaining is None:
        return chess.engine.Limit(depth=DEPTH, time=30)
    return chess.engine.Limit(time=seconds, depth=DEPTH or None)


def resilient(task, opener=process):
    for attempt in range(2):
        try:
            with opener() as engine:
                return task(engine), attempt
        except (chess.engine.EngineError, TimeoutError, OSError, EOFError):
            if attempt:
                raise


class EnginePool:
    """Keep a warm process per game between moves, bounded by worker capacity."""

    def __init__(self, capacity):
        self.capacity = capacity
        self.lock = threading.Lock()
        self.idle = {}
        self.busy = set()

    def reap(self, active):
        with self.lock:
            for gid, (manager, _, stamp) in list(self.idle.items()):
                if gid not in active or time.monotonic() - stamp > 60:
                    self.idle.pop(gid)
                    manager.__exit__(None, None, None)

    @contextmanager
    def borrow(self, gid):
        with self.lock:
            if gid in self.busy:
                raise RuntimeError("Game already has a running search")
            cached = self.idle.pop(gid, None)
            if not cached and len(self.busy) + len(self.idle) >= self.capacity:
                oldest = next(iter(self.idle))
                manager, _, _ = self.idle.pop(oldest)
                manager.__exit__(None, None, None)
            self.busy.add(gid)
        keep = False
        try:
            if cached:
                manager, engine, _ = cached
            else:
                manager = process()
                engine = manager.__enter__()
            try:
                yield engine
            except BaseException:
                manager.__exit__(None, None, None)
                raise
            else:
                keep = True
        finally:
            with self.lock:
                if keep:
                    self.idle[gid] = (manager, engine, time.monotonic())
                self.busy.discard(gid)
