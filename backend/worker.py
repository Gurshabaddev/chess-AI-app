"""Database-backed turn and review queue for a single local server."""

import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import chess
import chess.engine
from sqlalchemy import or_, select

from backend import game
from backend.db import Event, Game, Log, Profile
from engine import uci
from engine.profile import choose, classify, learn


def evaluate(engine, g):
    board = chess.Board(g.initial)
    limit = chess.engine.Limit(time=float(os.getenv("REVIEW_SECONDS", ".12")))

    def cp():
        outcome = board.outcome()
        if outcome:
            return (
                0 if outcome.winner is None else (10000 if outcome.winner else -10000)
            )
        return engine.analyse(board, limit)["score"].white().score(mate_score=10000)

    scores = [cp()]
    for m in g.moves:
        board.push_uci(m.uci)
        scores.append(cp())
    return scores


def decide(engine, g):
    board = game.position(g)
    remaining = game.clocks(g, time.time())[game.turn(g)] if g.base else None
    lines = uci.analyse(engine, board, uci.budget(remaining))
    best = lines[0]["score"]
    if g.reason == "Draw offered":
        # Score here is from the human's side.
        return {"agreement": best >= 150}
    if best <= 0 and (
        board.can_claim_threefold_repetition() or board.can_claim_fifty_moves()
    ):
        why = game.claim(board)
        if not why:
            why = next(
                (
                    reason
                    for m in board.legal_moves
                    if (reason := game.claim(board, m.uci()))
                ),
                None,
            )
        if why:
            return {"claim": why}
    if len(g.moves) >= 2:
        prior = g.moves[-2].cp
        if prior is not None:
            g.moves[-1].loss = classify(
                prior, best if board.turn else -best, not board.turn
            )[0]
    live = learn(g.snapshot, g)
    pressure = g.base > 0 and getattr(g, g.color) < min(30, g.base * 0.15)
    pick = choose(board, lines, live, pressure, uci.book_moves(board))
    return dict(
        pick=pick,
        lines=lines,
        loss=g.moves[-1].loss if g.moves else None,
        pressure=pressure,
        engine=engine.id.get("name"),
        options=uci.OPTIONS,
    )


def apply_decision(db, g, result, now):
    if game.flag(db, g, now):
        return
    if "agreement" in result:
        if result["agreement"]:
            game.finish(db, g, "1/2-1/2", "agreement", now)
        else:
            g.reason = "Draw declined"
            g.revision += 1
    elif "claim" in result:
        game.finish(db, g, "1/2-1/2", result["claim"], now)
    else:
        board = game.position(g)
        if g.moves:
            g.moves[-1].loss = result["loss"]
        pick = result["pick"]
        game.play(db, g, board, pick["uci"], now)
        g.moves[-1].cp = pick["score"] * (-1 if board.turn else 1)


def complete_review(db, g, scores):
    g.initial_cp = scores[0]
    for index, m in enumerate(g.moves):
        m.cp = scores[index + 1]
        m.loss, m.label = classify(scores[index], m.cp, " b " in m.fen)
    g.review = "complete"
    g.revision += 1
    reset = db.scalar(
        select(Event)
        .filter_by(user_id=g.user_id, action="reset")
        .order_by(Event.id.desc())
        .limit(1)
    )
    if not reset or reset.at < g.started:
        p = db.get(Profile, g.user_id)
        p.data = learn(p.data, g, True)
        p.version += 1
        game.event(db, g.user_id, "learn", g, version=p.version)


def job(database, gid, engines=None):
    with database.session() as db:
        copy = db.get(Game, gid)
        if not needed(copy):
            return
        revision = copy.revision
        review = copy.review == "pending"
        list(copy.moves)
        db.expunge_all()
    try:

        def acquire():
            return engines.borrow(gid) if engines else uci.process()

        result, retries = uci.resilient(
            lambda e: (evaluate if review else decide)(e, copy), acquire
        )
        with database.session() as db:
            g = db.get(Game, gid)
            if g.revision != revision:
                return
            if review:
                complete_review(db, g, result)
            else:
                apply_decision(db, g, result, time.time())
            details = {} if review else result
            db.add(
                Log(
                    game_id=gid,
                    details=dict(
                        revision=revision, retries=retries, review=review, **details
                    ),
                )
            )
    except Exception as exc:
        logging.exception("Engine job failed for game %s", gid)
        with database.session() as db:
            g = db.get(Game, gid)
            if g.revision != revision:
                return
            if review:
                g.review = "failed"
            else:
                for color, left in game.clocks(g, time.time()).items():
                    setattr(g, color, left)
            g.revision += 1
            g.error = "Engine unavailable. Check Stockfish and retry."
            db.add(
                Log(
                    game_id=gid,
                    details={"error": type(exc).__name__, "revision": revision},
                )
            )


def needed(g):
    return (
        g
        and not g.error
        and (
            g.review == "pending"
            or (
                g.result == "*"
                and (game.turn(g) != g.color or g.reason == "Draw offered")
            )
        )
    )


class Worker:
    def __init__(self, database):
        self.database = database
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        capacity = int(os.getenv("ENGINE_JOBS", "2"))
        self.pool = ThreadPoolExecutor(max_workers=capacity)
        self.engines = uci.EnginePool(capacity)
        self.jobs = {}

    def tick(self):
        active = set()
        with self.database.session() as db:
            query = (
                select(Game)
                .where(or_(Game.result == "*", Game.review == "pending"))
                .order_by(Game.result)
            )
            for g in db.scalars(query):
                game.flag(db, g, time.time())
                active.add(g.id)
                if needed(g) and g.id not in self.jobs:
                    self.jobs[g.id] = self.pool.submit(
                        job, self.database, g.id, self.engines
                    )
        self.engines.reap(active)
        for gid, task in list(self.jobs.items()):
            if task.done():
                del self.jobs[gid]
                task.result()

    def run(self):
        while not self.stop.wait(0.1):
            try:
                self.tick()
            except Exception:
                logging.exception("Worker tick failed")
                self.stop.wait(1)

    def close(self):
        self.stop.set()
        self.thread.join()
        self.pool.shutdown(cancel_futures=True)
        self.engines.reap(set())
