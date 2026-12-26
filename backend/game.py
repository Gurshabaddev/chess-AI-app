"""Rules, clocks and bookkeeping. Call inside a transaction."""

import os
import secrets
import time
from datetime import UTC, datetime

import chess
import chess.pgn
from fastapi import HTTPException
from sqlalchemy import select

from backend.db import Event, Game, Ply, Profile
from engine.profile import MODEL, accuracy, score_game, side


def reject(message, code=409):
    raise HTTPException(code, message)


def event(db, uid, action, game=None, **details):
    db.add(
        Event(
            user_id=uid,
            action=action,
            game_id=game.id if game else None,
            details=details,
        )
    )


def owned(db, uid, gid):
    g = db.get(Game, gid)
    if not g or uid != g.user_id:
        reject("Game not found", 404)
    return g


def position(g):
    b = chess.Board(g.initial)
    for m in g.moves:
        b.push_uci(m.uci)
    return b


def create(db, uid, config):
    active = db.scalars(select(Game).filter_by(user_id=uid, result="*")).all()
    for previous in active:
        flag(db, previous, time.time())
    if sum(g.result == "*" for g in active) >= int(os.getenv("ACTIVE_LIMIT", "1")):
        reject("Finish your current game first.")
    try:
        b = chess.Board(config.fen.strip() or chess.STARTING_FEN)
        if (
            not b.is_valid()
            or b.fullmove_number > 1000000
            or b.halfmove_clock > 1000000
            or "~" in config.fen
        ):
            raise ValueError
    except ValueError:
        reject("Invalid standard chess position.", 422)
    color = (
        secrets.choice(["white", "black"]) if config.color == "random" else config.color
    )
    p = db.get(Profile, uid)
    g = Game(
        user_id=uid,
        color=color,
        base=config.base,
        inc=config.inc if config.base else 0,
        takebacks=int(config.takebacks),
        white=config.base,
        black=config.base,
        since=time.time(),
        initial=b.fen(),
        profile_version=p.version,
        snapshot=p.data,
        model=MODEL,
    )
    db.add(g)
    db.flush()
    event(db, uid, "start", g, version=p.version, color=color)
    adjudicate(db, g, b)
    return g


def finish(db, g, result, reason, now=None):
    if g.result != "*":
        return
    if now is not None:
        for color, seconds in clocks(g, now).items():
            setattr(g, color, seconds)
    g.result = result
    g.reason = reason
    g.error = ""
    g.revision += 1
    g.review = "pending" if g.moves else "complete"
    p = db.get(Profile, g.user_id)
    data = dict(p.data)
    score_game(data, g.color == "white", result)
    p.data = data
    p.version += 1
    event(db, g.user_id, "finished", g, result=result, reason=reason, version=p.version)


def adjudicate(db, g, b):
    outcome = b.outcome(claim_draw=False)
    if outcome:
        finish(
            db, g, outcome.result(), outcome.termination.name.replace("_", " ").lower()
        )


def turn(g):
    return (
        "white"
        if (g.moves[-1].fen if g.moves else g.initial).split()[1] == "w"
        else "black"
    )


def clocks(g, now):
    values = {"white": g.white, "black": g.black}
    if g.result == "*" and g.base and not g.error:
        values[turn(g)] = max(0, values[turn(g)] - max(0, now - g.since))
    return values


def flag(db, g, now):
    if not g.base or g.result != "*" or g.error:
        return False
    color = turn(g)
    if clocks(g, now)[color] > 0:
        return False
    setattr(g, color, 0)
    b = position(g)
    if b.has_insufficient_material(not b.turn):
        finish(db, g, "1/2-1/2", "time out vs insufficient material")
    else:
        finish(db, g, "0-1" if b.turn else "1-0", "time out")
    return True


def legal(b, uci):
    try:
        move = chess.Move.from_uci(uci)
        if move not in b.legal_moves:
            raise ValueError
        return move
    except ValueError:
        reject("Illegal move.", 422)


def play(db, g, b, uci, now):
    m = legal(b, uci)
    actor = side(b.turn)
    elapsed = max(0, now - g.since)
    if g.base:
        setattr(g, actor, clocks(g, now)[actor] + g.inc)
    san = b.san(m)
    b.push(m)
    g.moves.append(
        Ply(
            uci=uci,
            san=san,
            fen=b.fen(),
            number=len(g.moves) + 1,
            white=g.white,
            black=g.black,
            seconds=elapsed,
        )
    )
    g.since = now
    g.reason = ""
    g.revision += 1
    adjudicate(db, g, b)


def claim(b, intended=""):
    if b.is_repetition(3):
        return "threefold repetition"
    if b.is_fifty_moves():
        return "fifty moves"
    if intended:
        after = b.copy()
        after.push(legal(b, intended))
        return claim(after)
    return None


def action(db, g, cmd, now):
    if flag(db, g, now):
        return
    if cmd.revision != g.revision:
        reject("Position changed. Refresh the board.")
    if g.result != "*":
        if (
            cmd.action == "tips"
            and g.review == "complete"
            and g.moves
            and not (g.moves[0].insight or {}).get("pv")
        ):
            g.review = "pending"
            g.revision += 1
            return
        if cmd.action == "retry" and g.review == "failed":
            g.review = "pending"
            g.error = ""
            g.revision += 1
            return
        reject("This game has ended.")
    b = position(g)
    if cmd.action == "resign":
        finish(db, g, "0-1" if g.color == "white" else "1-0", "resignation", now)
    elif cmd.action == "retry" and g.error:
        g.since = now
        g.error = ""
        g.revision += 1
    elif cmd.action == "takeback":
        if not g.takebacks or not g.moves:
            reject("Takebacks unavailable.")
        count = 2 if turn(g) == g.color else 1
        if len(g.moves) < count:
            reject("Play a move first.")
        del g.moves[-count:]
        g.white = g.moves[-1].white if g.moves else g.base
        g.black = g.moves[-1].black if g.moves else g.base
        g.since = now
        g.error = g.reason = ""
        g.revision += 1
        event(db, g.user_id, "takeback", g)
    elif turn(g) != g.color or g.error:
        reject("Wait for your turn.")
    elif cmd.action == "move":
        play(db, g, b, cmd.uci, now)
    elif cmd.action == "claim":
        why = claim(b, cmd.uci)
        if not why:
            reject("No draw claim in that position.")
        finish(db, g, "1/2-1/2", why, now)
    elif cmd.action == "offer":
        if g.reason:
            reject("An offer has already been made this turn.")
        g.reason = "Draw offered"
        g.revision += 1
    else:
        reject("Action unavailable.")


def export(g, name, annotated=False):
    b = position(g)
    pgn = chess.pgn.Game.from_board(b)
    pgn.headers.update(
        Event="REAL AI Chess",
        Site="Local",
        Result=g.result,
        White=name if g.color == "white" else "Stockfish",
        Black=name if g.color == "black" else "Stockfish",
        Date=datetime.fromtimestamp(g.started, UTC).strftime("%Y.%m.%d"),
        TimeControl=f"{g.base}+{g.inc}" if g.base else "-",
    )
    if annotated and g.review == "complete":
        node = pgn
        for m in g.moves:
            parent = node
            node = parent.variation(0)
            tip = m.insight or {}
            if m.label:
                node.comment = f"{m.label}. {m.loss} cp lost."
            if tip.get("pv") and tip["pv"][0] != m.uci and (m.loss or 0) >= 35:
                parent.add_line(
                    [chess.Move.from_uci(u) for u in tip["pv"]],
                    starting_comment="Stockfish",
                )
    return str(pgn)


def practice(g, number):
    """A read-only exercise from a completed game. No play clock or writes."""
    if g.result == "*" or g.review != "complete" or not 1 <= number <= len(g.moves):
        reject("Select a move from a completed review.")
    move = g.moves[number - 1]
    pv = (move.insight or {}).get("pv")
    board = chess.Board(g.moves[number - 2].fen if number > 1 else g.initial)
    if not pv or side(board.turn) != g.color or move.uci == pv[0]:
        reject("No alternate move to practice here.")
    legal_moves = [m.uci() for m in board.legal_moves]

    def frame():
        return dict(
            fen=board.fen(),
            check=chess.square_name(board.king(board.turn))
            if board.is_check()
            else None,
        )

    frames = [frame()]
    for uci in pv:
        san = board.san(board.parse_uci(uci))
        board.push_uci(uci)
        frames.append(dict(**frame(), san=san, uci=uci))
    return dict(number=number, frames=frames, legal=legal_moves)


def summary(g):
    return {
        k: getattr(g, k)
        for k in (
            "id",
            "started",
            "color",
            "base",
            "inc",
            "result",
            "reason",
            "review",
            "revision",
        )
    }


def state(g, now):
    b = position(g)
    playing = g.result == "*"
    human = playing and side(b.turn) == g.color and not g.error
    # A null move only constructs a preview. It is never written to the game.
    premoves = []
    if playing and not human and not g.error and not b.is_check():
        preview = b.copy(stack=False)
        preview.push(chess.Move.null())
        premoves = [m.uci() for m in preview.legal_moves]
    moves = []
    losses = []
    review = not playing and g.review == "complete"
    for m in g.moves:
        item = dict(uci=m.uci, san=m.san, fen=m.fen, white=m.white, black=m.black)
        if review:
            item.update(
                cp=m.cp,
                loss=m.loss,
                label=m.label,
                insight=m.insight,
                seconds=round(m.seconds, 2),
            )
            if (
                m.loss is not None
                and ("black" if " w " in m.fen else "white") == g.color
            ):
                losses.append(m.loss)
        moves.append(item)
    intended = []
    if (
        human
        and (b.can_claim_threefold_repetition() or b.can_claim_fifty_moves())
        and not claim(b)
    ):
        intended = [m.uci() for m in b.legal_moves if claim(b, m.uci())]
    return dict(
        **summary(g),
        **clocks(g, now),
        fen=b.fen(),
        initial=g.initial,
        moves=moves,
        check=chess.square_name(b.king(b.turn)) if b.is_check() else None,
        turn=side(b.turn),
        legal=[m.uci() for m in b.legal_moves] if human else [],
        premoves=premoves,
        claim=bool(human and claim(b)),
        intended=intended,
        takebacks=bool(g.takebacks),
        error=g.error,
        accuracy=accuracy(losses),
        initial_cp=g.initial_cp if review else None,
        model=g.model,
        profile_version=g.profile_version,
    )
