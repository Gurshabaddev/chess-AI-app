import io
import time

import chess
import chess.pgn
from sqlalchemy import select

from backend import worker
from backend.db import Game, Token, User
from backend.main import digest
from tests.test_api import act, create


def test_save_guest_session_and_isolation(client, database):
    assert client.post("/api/guest").status_code == 201
    assert client.get("/api/me").json()["guest"]
    g = create(client, base=0)
    assert '[White "Guest"]' in client.get("/api/games/1/pgn").text
    assert client.post("/api/guest").status_code == 409
    old = client.cookies.get("chess_session")
    account = {"name": "player", "password": "testing-only-123"}
    assert client.post("/api/save-guest", json=account).status_code == 200
    assert not client.get("/api/me").json()["guest"]
    assert client.post("/api/save-guest", json=account).status_code == 409
    assert client.post("/api/guest").status_code == 409
    assert client.cookies.get("chess_session") != old
    with database.session() as db:
        assert not db.get(Token, digest(old))
        assert db.scalar(select(User)).password.startswith("$argon2id")
    client.post("/api/logout")
    assert client.post("/api/guest").status_code == 201
    assert client.get("/api/games/1").status_code == 404
    assert client.post("/api/save-guest", json=account).status_code == 409
    client.post("/api/logout")
    assert client.post("/api/login", json=account).status_code == 200
    assert client.get("/api/games/1").json() == g


def test_review_practice_and_pgn(player, database, monkeypatch):
    monkeypatch.setenv("REVIEW_SECONDS", ".05")
    g = create(player, base=0, fen="7k/5Q2/5K2/8/8/8/8/8 w - - 0 1")
    # Instead of Qg7# the human gives stalemate with Qg6.
    url = "/api/games/1"
    exercise = url + "/practice/1"
    assert player.get(exercise).status_code == 409
    g = act(player, g, "move", "f7g6").json()
    assert g["reason"] == "stalemate" and g["review"] == "pending"
    assert "insight" not in g["moves"][0]
    assert player.get(exercise).status_code == 409
    assert player.get("/api/games?practice=true").json()[0]["practice"] == 0
    worker.job(database, 1)
    reviewed = player.get(url).json()
    move = reviewed["moves"][0]
    assert player.get("/api/games?practice=true").json()[0]["practice"] == 1
    assert move["label"] == "Missed win" and move["insight"]["best"].endswith("#")
    assert move["seconds"] >= 0
    profile = player.get("/api/profile").json()
    lesson = player.get(exercise).json()
    assert lesson["frames"][0]["fen"] == g["initial"]
    assert lesson["frames"][1]["uci"] in lesson["legal"]
    assert chess.Board(lesson["frames"][1]["fen"]).is_checkmate()
    assert player.get(url + "/practice/0").status_code == 409
    assert player.get(url + "/practice/2").status_code == 409
    assert player.get(url).json() == reviewed
    assert player.get("/api/profile").json() == profile
    assert "Stockfish" not in player.get(url + "/pgn").text.split("\n\n")[-1]
    pgn = chess.pgn.read_game(io.StringIO(player.get(url + "/pgn?annotated=true").text))
    assert not pgn.errors and len(pgn.variations) == 2
    assert pgn.variations[1].board().is_checkmate()
    assert pgn.variations[0].board().is_stalemate()
    assert "Missed win" in pgn.variations[0].comment
    assert act(player, reviewed, "tips").status_code == 409
    player.post("/api/logout")
    player.post("/api/guest")
    assert player.get(exercise).status_code == 404
    assert player.get("/api/games?practice=true").json() == []


def test_black_practice_on_imported_move_number(player, database, monkeypatch):
    monkeypatch.setenv("REVIEW_SECONDS", ".05")
    g = create(player, base=0, color="black", fen="8/8/8/8/8/5k2/5q2/7K b - - 0 47")
    assert g["model"] == "profile-3"
    result = act(player, g, "move", "f2g3").json()
    assert result["reason"] == "stalemate"
    worker.job(database, g["id"])
    tip = player.get("/api/games/1").json()["moves"][0]["insight"]
    assert tip["line"].startswith("47...") and tip["best"].endswith("#")
    assert player.get("/api/games?practice=true").json()[0]["practice"] == 1
    exercise = player.get("/api/games/1/practice/1").json()
    assert exercise["frames"][0]["fen"] == g["initial"]
    assert exercise["frames"][1]["check"] == "h1"
    assert chess.Board(exercise["frames"][1]["fen"]).is_checkmate()


def test_backfill_keeps_rating_scores_and_stats(player, database, monkeypatch):
    monkeypatch.setenv("REVIEW_SECONDS", ".03")
    g = act(player, create(player, base=0), "move", "e2e4").json()
    act(player, g, "resign")
    with database.session() as db:
        worker.complete_review(db, db.get(Game, 1), [40, -42])
    before = player.get("/api/profile").json()
    old = player.get("/api/games/1").json()
    assert not old["moves"][0]["insight"]
    assert act(player, old, "tips").json()["review"] == "pending"
    worker.job(database, 1)
    now = player.get("/api/games/1").json()
    assert now["moves"][0]["insight"]["pv"]
    assert now["accuracy"] == old["accuracy"] and now["initial_cp"] == 40
    assert player.get("/api/profile").json() == before


def test_no_live_coaching_or_decision_leak(player, database):
    g = create(player, base=0, color="black")
    with database.session() as db:
        current = db.get(Game, g["id"])
        worker.apply_decision(
            db,
            current,
            dict(
                lines=[dict(uci="e2e4", score=22)],
                pick=dict(
                    uci="d2d4",
                    score=22,
                    reason={"key": "complex", "errors": 5, "n": 7},
                    gap=0,
                ),
            ),
            time.time(),
        )
    live = player.get("/api/games/1").json()
    assert "insight" not in live["moves"][0]
    assert live["initial_cp"] is None
    assert player.get("/api/games/1/practice/1").status_code == 409
    act(player, live, "resign")
    with database.session() as db:
        worker.complete_review(
            db, db.get(Game, 1), [10, 20], [dict(best="d4", pv=["d2d4"], line="1. d4")]
        )
    m = player.get("/api/games/1").json()["moves"][0]
    assert m["insight"]["decision"]["top"] == "e4"
    assert m["label"] == "Best"
    assert player.get("/api/games/1/practice/1").status_code == 409
