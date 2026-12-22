import io
import time

import chess
import chess.pgn
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect

from backend import game, worker
from backend.db import Event, Game, Log, Token, User
from backend.main import Command, create_app
from engine import uci


def create(c, **kwargs):
    response = c.post("/api/games", json=kwargs)
    assert response.status_code == 201, response.text
    return response.json()


def act(c, g, action, uci=""):
    return c.post(
        f"/api/games/{g['id']}",
        json={"action": action, "uci": uci, "revision": g["revision"]},
    )


def test_auth_and_isolation(client, database):
    sample = {"name": "runner", "password": "temporary-pass"}
    assert client.get("/api/profile").status_code == 401
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/api/live/1"):
        pass
    assert (
        client.post(
            "/api/register", json=sample, headers={"origin": "https://other.example"}
        ).status_code
        == 403
    )
    assert client.post("/api/register", json=sample).status_code == 201
    assert client.post("/api/register", json=sample).status_code == 409
    g = create(client)
    with database.session() as db:
        assert db.scalar(select(User)).password.startswith("$argon2id")
        assert db.scalar(select(Token)).digest != client.cookies.get("chess_session")
    client.post("/api/logout")
    assert client.get("/api/games").status_code == 401
    assert (
        client.post("/api/login", json={**sample, "password": "wrong-pass"}).status_code
        == 401
    )
    assert (
        client.post("/api/register", json={**sample, "name": "other"}).status_code
        == 201
    )
    assert client.get("/api/games").json() == []
    assert client.get("/api/games/1/pgn").status_code == 404
    assert act(client, g, "resign").status_code == 404
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/api/live/1"):
        pass
    assert client.post("/api/login", json=sample).status_code == 200
    assert client.get("/api/games/1").json()["id"] == g["id"]
    with database.session() as db:
        assert list(db.scalars(select(Event.action).order_by(Event.id))) == [
            "login",
            "start",
            "login",
            "login",
        ]


def test_rate_limit(player):
    for _ in range(5):
        assert player.post("/api/profile/reset").status_code == 200
    assert player.post("/api/profile/reset").status_code == 429


def test_premove_is_a_preview_only(player, database):
    g = create(player, color="black")
    assert g["legal"] == [] and "e7e5" in g["premoves"]
    assert act(player, g, "move", "e7e5").status_code == 409
    with database.session() as db:
        match = db.get(Game, g["id"])
        game.play(db, match, game.position(match), "e2e4", time.time())
    current = player.get("/api/games/1").json()
    assert current["premoves"] == [] and "e7e5" in current["legal"]
    assert act(player, current, "move", "e7e5").status_code == 200


def test_illegal_stale_limit_and_pgn(player):
    assert (
        player.post("/api/games", json={"fen": "8/8/8/8/8/8/8/8 w - - 0 1"}).status_code
        == 422
    )
    g = create(player)
    assert player.post("/api/games", json={}).status_code == 409
    assert player.post("/api/profile/reset").status_code == 409
    for move in ["e2e5", "e7e5", "0000", "abcd"]:
        assert act(player, g, "move", move).status_code == 422
    assert act(player, g, "claim").status_code == 409
    moved = act(player, g, "move", "e2e4").json()
    assert act(player, g, "resign").status_code == 409
    assert act(player, moved, "move", "e7e5").status_code == 409
    assert act(player, moved, "takeback").status_code == 409
    assert player.get("/api/games/1").json()["moves"] == moved["moves"]
    assert "cp" not in moved["moves"][0]
    assert act(player, moved, "resign").json()["result"] == "0-1"
    parsed = chess.pgn.read_game(io.StringIO(player.get("/api/games/1/pgn").text))
    assert parsed.headers["Result"] == "0-1"
    assert parsed.end().board().fen() == moved["fen"]


def test_reconnect_and_restart(player, database):
    g = create(player, base=0, takebacks=True)
    with player.websocket_connect("/api/live/1") as socket:
        assert len(socket.receive_json()["legal"]) == 20
        socket.send_json({"action": "move", "uci": "e2e4", "revision": 0})
        data = socket.receive_json()
        assert data["moves"][0]["san"] == "e4"
    with player.websocket_connect("/api/live/1") as ws:
        assert ws.receive_json() == data
    with TestClient(create_app(database, False)) as after:
        after.cookies.update(player.cookies)
        assert after.get("/api/games/1").json() == data
        restored = act(after, data, "takeback").json()
        assert restored["fen"] == g["fen"] and restored["moves"] == []
        assert act(after, restored, "move", "d2d4").status_code == 200


def test_time_and_increment(player, database):
    create(player, base=60, inc=2, takebacks=True)
    with database.session() as db:
        g = db.get(Game, 1)
        t = g.since
        game.action(db, g, Command(revision=0, action="move", uci="e2e4"), t + 5)
        assert g.white == 57
        game.play(db, g, game.position(g), "c7c5", t + 9)
        assert game.clocks(g, t + 11) == {"white": 55, "black": 58}
        game.action(db, g, Command(revision=2, action="takeback"), t + 11)
        assert not g.moves and g.white == 60 and g.black == 60
        game.action(db, g, Command(revision=3, action="resign"), t + 15)
        assert game.clocks(g, t + 40) == {"white": 56, "black": 60}


@pytest.mark.parametrize(
    "fen,expected", [("", "0-1"), ("k7/8/8/8/8/8/8/4K2R w - - 0 1", "1/2-1/2")]
)
def test_flag_offline(player, database, fen, expected):
    create(player, base=1, fen=fen)
    with database.session() as db:
        db.get(Game, 1).since = time.time() - 5
    worker.Worker(database).tick()
    for _ in range(2):
        g = player.get("/api/games/1").json()
        assert g["result"] == expected and g["white"] == 0
    assert player.get("/api/profile").json()["games"] == 1


@pytest.mark.parametrize("accept", [True, False])
def test_draw_agreement(player, database, accept):
    g = create(player, base=0)
    assert act(player, g, "offer").json()["reason"] == "Draw offered"
    with database.session() as db:
        game1 = db.get(Game, 1)
        worker.apply_decision(db, game1, {"agreement": accept}, time.time())
    assert player.get("/api/games/1").json()["result"] == ("1/2-1/2" if accept else "*")


def test_win_review_reset_and_snapshot(player, database, monkeypatch):
    monkeypatch.setenv("REVIEW_SECONDS", ".03")
    g = create(player, fen="7k/5Q2/5K2/8/8/8/8/8 w - - 0 1", base=0)
    g = act(player, g, "move", "f7g7").json()
    assert g["reason"] == "checkmate" and g["result"] == "1-0"
    assert player.get("/api/profile").json()["wins"] == 1
    worker.job(database, 1)
    worker.job(database, 1)
    saved = player.get("/api/games/1").json()
    assert saved["review"] == "complete" and saved["accuracy"] == 100
    p = player.get("/api/profile").json()
    assert (
        p["moves"] == 1
        and p["wins"] == 1
        and p["rating"] > 1500
        and p["confidence"] > 0
    )
    assert p["results"]["queen ending"]["points"] == 1
    assert player.post("/api/profile/reset").status_code == 200
    assert player.get("/api/profile").json()["games"] == 0
    assert player.get("/api/games/1").json() == saved
    with database.session() as db:
        assert db.get(Game, 1).snapshot["games"] == 0
        assert db.scalar(select(Event).filter_by(action="reset"))


def test_late_review_cannot_undo_reset(player, database):
    g = act(player, create(player), "move", "e2e4").json()
    act(player, g, "resign")
    player.post("/api/profile/reset")
    with database.session() as db:
        worker.complete_review(db, db.get(Game, 1), [20, 30])
    assert player.get("/api/profile").json()["moves"] == 0


def test_real_engine_recovery_and_retry(player, database, monkeypatch):
    monkeypatch.setattr(uci, "TIME", 0.05)
    g = create(player, color="black", base=0)
    monkeypatch.setenv("STOCKFISH_PATH", "does-not-exist-chess-test.exe")
    worker.job(database, 1)
    paused = player.get("/api/games/1").json()
    assert paused["error"] and paused["fen"] == g["fen"]
    monkeypatch.delenv("STOCKFISH_PATH")
    act(player, paused, "retry")
    worker.job(database, 1)
    actual = player.get("/api/games/1").json()
    assert (
        not actual["error"] and actual["turn"] == "black" and len(actual["moves"]) == 1
    )
    with database.session() as db:
        assert (
            db.scalars(select(Log).order_by(Log.id)).all()[-1].details["pick"]["uci"]
            == actual["moves"][0]["uci"]
        )
