from types import SimpleNamespace

import chess
import chess.engine
import pytest

from engine import uci
from engine.profile import choose, classify, empty, learn, threats


def test_warm_process_limit_and_eviction():
    pool = uci.EnginePool(1)
    try:
        with pool.borrow(100) as first:
            with pytest.raises(RuntimeError), pool.borrow(100):
                pass
        with pool.borrow(100) as again:
            assert again is first
        with pool.borrow(200) as second:
            assert first.returncode.done() and second is not first
    finally:
        pool.reap(set())
    assert second.returncode.done()


def test_engine_crash_recovery():
    called = []

    def crash_once(engine):
        called.append(engine)
        if len(called) == 1:
            engine.quit()
        return uci.analyse(engine, chess.Board(), chess.engine.Limit(depth=3), 2)

    lines, retries = uci.resilient(crash_once)
    assert len(lines) == 2 and retries == 1 and len(called) == 2
    assert all(e.returncode.done() for e in called)


def test_exact_ties_only_and_legacy_behavior():
    b = chess.Board()
    lines = [{"uci": "e2e4", "score": 35}, {"uci": "d2d4", "score": 30}]
    p = empty()
    assert choose(b, lines, p)["uci"] == "e2e4"
    p["results"]["black · 1. d4"] = {"n": 12, "points": 0}
    assert choose(b, lines, p, model="profile-1")["uci"] == "d2d4"
    assert choose(b, lines, p, model="profile-2")["uci"] == "d2d4"
    lines[1]["score"] = 35
    pick = choose(b, lines, p)
    assert pick["uci"] == "d2d4" and pick["reason"]["n"] == 12 and pick["gap"] == 0
    for best, second in [(35, 34), (35, 24), (9998, 9998), (9998, 9997), (4, 0)]:
        lines[0]["score"] = best
        lines[1]["score"] = second
        assert choose(b, lines, p)["uci"] == "e2e4"
    assert b.fen() == chess.STARTING_FEN


def test_sparse_or_shared_signal_cannot_break_ties():
    b = chess.Board()
    lines = [dict(uci="e2e4", score=0), dict(uci="d2d4", score=0)]
    p = empty()
    p["results"]["black · 1. d4"] = {"n": 2, "points": 0}
    p["contexts"]["opening"] = dict(n=30, errors=29)
    assert choose(b, lines, p)["uci"] == "e2e4"
    p["results"]["black · 1. d4"]["n"] = 10
    p["results"]["black · 1. e4"] = {"n": 10, "points": 0}
    assert choose(b, lines, p)["uci"] == "e2e4"


def test_pattern_requires_six_observations():
    from engine.profile import signals

    b = chess.Board("4r1k1/8/8/8/8/8/4B3/4K3 w - - 0 1")
    p = empty()
    p["contexts"]["pin"] = dict(n=5, errors=5)
    assert not signals(b, p, False)
    p["contexts"]["pin"]["n"] = 6
    assert signals(b, p, False)["pin"]["errors"] == 5
    p["contexts"]["pin"]["errors"] = 1
    assert not signals(b, p, False)


def test_learning():
    g = SimpleNamespace(
        color="white",
        initial=chess.STARTING_FEN,
        base=60,
        inc=0,
        result="0-1",
        moves=[SimpleNamespace(uci="e2e4", white=4, seconds=56, loss=180)],
    )
    prev = empty()
    p = learn(prev, g, True)
    assert prev == empty()
    assert p["results"]["white · 1. e4"] == {"n": 1, "points": 0}
    assert p["contexts"]["ordinary under pressure"]["errors"] == 1
    assert p["contexts"]["time trouble"]["seconds"] == 56
    assert p["contexts"]["opening"]["blunders"] == 1
    assert classify(300, -60, True) == (360, "Missed win")
    assert classify(-80, 20, False) == (100, "Mistake")
    assert classify(10, -190, True) == (200, "Blunder")


def test_tactical_tags():
    b = chess.Board("4r1k1/8/8/8/8/8/4B3/4K3 w - - 0 1")
    assert "pin" in threats(b, True)
    b = chess.Board("6k1/8/8/8/8/2n5/8/1Q1K4 w - - 0 1")
    assert {"fork", "overlooked check", "hanging piece"} <= threats(b, True)
    b = chess.Board("6k1/8/8/8/8/8/8/r2K2Q1 w - - 0 1")
    assert "skewer" in threats(b, True)
