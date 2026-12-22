import chess
import pytest
from fastapi import HTTPException

from backend import game
from backend.db import Profile, User
from backend.main import Command, Settings
from engine.profile import empty


def perft(board, d):
    if d == 1:
        return board.legal_moves.count()
    nodes = 0
    for m in board.legal_moves:
        board.push(m)
        nodes += perft(board, d - 1)
        board.pop()
    return nodes


@pytest.mark.parametrize(
    "fen,expected",
    [
        (chess.STARTING_FEN, [20, 400, 8902, 197281]),
        ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", [14, 191, 2812]),
        (
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            [48, 2039, 97862],
        ),
    ],
)
def test_perft(fen, expected):
    assert [perft(chess.Board(fen), d + 1) for d in range(len(expected))] == expected


@pytest.mark.parametrize("turn,rank", [("w", "1"), ("b", "8")])
def test_castling(turn, rank):
    b = chess.Board("r3k2r/8/8/8/8/8/8/R3K2R " + turn + " KQkq - 0 1")
    for f in "cg":
        assert b.is_castling(game.legal(b, "e" + rank + f + rank))


@pytest.mark.parametrize(
    "placement,rights",
    [
        ("4k3/8/8/8/8/8/8/4K2R", "-"),
        ("k3r3/8/8/8/8/8/8/4K2R", "K"),
        ("k4r2/8/8/8/8/8/8/4K2R", "K"),
        ("k5r1/8/8/8/8/8/8/4K2R", "K"),
        ("4k3/8/8/8/8/8/8/4KB1R", "K"),
    ],
)
def test_no_castling_out_through_into_check_or_blocked(placement, rights):
    with pytest.raises(HTTPException):
        game.legal(chess.Board(placement + " w " + rights + " - 0 1"), "e1g1")


def test_en_passant_and_pin():
    b = chess.Board("k7/8/8/3pP3/8/8/8/4K3 w - d6 0 2")
    b.push(game.legal(b, "e5d6"))
    assert b.piece_at(chess.D5) is None
    with pytest.raises(HTTPException):
        game.legal(chess.Board("k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 2"), "e5d6")


@pytest.mark.parametrize("piece", "qrbn")
def test_promotion(player, piece):
    g = player.post("/api/games", json={"fen": "7k/P7/8/8/8/8/8/K7 w - - 0 1"}).json()
    path = "/api/games/" + str(g["id"])
    assert (
        player.post(
            path, json={"revision": 0, "action": "move", "uci": "a7a8"}
        ).status_code
        == 422
    )
    g = player.post(
        path, json={"revision": 0, "action": "move", "uci": "a7a8" + piece}
    ).json()
    assert g["fen"][0] == piece.upper()
    assert "=" + piece.upper() in g["moves"][0]["san"]


@pytest.mark.parametrize(
    "fen,reason,result",
    [
        ("7k/6Q1/5K2/8/8/8/8/8 b - - 0 1", "checkmate", "1-0"),
        ("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1", "stalemate", "1/2-1/2"),
        ("k7/8/8/8/8/8/8/4K1B1 w - - 0 1", "insufficient material", "1/2-1/2"),
        ("k7/8/8/8/8/8/8/4K2R w - - 150 76", "seventyfive moves", "1/2-1/2"),
    ],
)
def test_automatic_draws_and_mate(player, fen, reason, result):
    g = player.post("/api/games", json={"fen": fen}).json()
    assert (g["reason"], g["result"]) == (reason, result)


@pytest.mark.parametrize("count,intended", [(99, "h1h2"), (100, "")])
def test_fifty(player, count, intended):
    g = player.post(
        "/api/games", json={"fen": f"k7/8/8/8/8/8/8/4K2R w - - {count} 76"}
    ).json()
    assert g["result"] == "*"
    assert g["claim"] or intended in g["intended"]
    g = player.post(
        f"/api/games/{g['id']}",
        json={"action": "claim", "revision": 0, "uci": intended},
    ).json()
    assert g["reason"] == "fifty moves"


@pytest.mark.parametrize("repeats", [2, 4])
def test_repetition(database, repeats):
    with database.session() as db:
        u = User(name="chess", password="unused")
        db.add(u)
        db.flush()
        db.add(Profile(user_id=u.id, data=empty()))
        g = game.create(db, u.id, Settings(base=0))
        b = game.position(g)
        for index, move in enumerate(["g1f3", "g8f6", "f3g1", "f6g8"] * repeats):
            if index == 7:
                assert game.claim(b, move) == "threefold repetition"
            game.play(db, g, b, move, g.since + 1)
        if repeats == 2:
            assert g.result == "*"
            game.action(db, g, Command(action="claim", revision=g.revision), g.since)
            assert g.reason == "threefold repetition"
        else:
            assert g.reason == "fivefold repetition"
        assert g.result == "1/2-1/2"
