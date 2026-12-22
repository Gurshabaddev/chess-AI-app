"""Versioned, explainable statistics. Scores in storage are from White's side."""

import math
from collections import Counter
from copy import deepcopy

import chess

MODEL = "profile-1"
MARGIN = 10
VALUE = [0, 1, 3, 3, 5, 9, 100]
TACTICS = ("fork", "pin", "skewer", "back rank", "hanging piece", "overlooked check")


def empty():
    return dict(
        games=0,
        wins=0,
        draws=0,
        losses=0,
        rating=1500,
        confidence=0,
        seconds=0,
        moves=0,
        habits={},
        contexts={},
        results={},
    )


def side(color):
    return "white" if color else "black"


def phase(b):
    heavy = sum(
        VALUE[p.piece_type] for p in b.piece_map().values() if 1 < p.piece_type < 6
    )
    if heavy <= 20:
        return "endgame"
    return "opening" if b.ply() < 20 else "middlegame"


def structure(b, color):
    files = Counter(chess.square_file(s) for s in b.pieces(chess.PAWN, color))
    if any(n > 1 for n in files.values()):
        return "doubled pawns"
    if any(f - 1 not in files and f + 1 not in files for f in files):
        return "isolated pawns"
    return "connected pawns" if files else "no pawns"


def endgame(b):
    for piece, name in [(5, "queen"), (4, "rook"), (3, "bishop"), (2, "knight")]:
        if b.pieces(piece, True) or b.pieces(piece, False):
            return name + " ending"
    return "pawn ending"


def threats(b, player):
    """Geometric warning signs, not proofs that a tactic wins material."""
    enemy = not player
    found = set()
    if b.is_check() and player == b.turn:
        found.add("overlooked check")
    king = b.king(player)
    if king is not None and chess.square_rank(king) == (0 if player else 7):
        if not any(
            chess.square_rank(t) != chess.square_rank(king)
            and not b.is_attacked_by(enemy, t)
            for t in b.attacks(king)
            if b.piece_at(t) is None
        ):
            found.add("back rank")
    for s, p in b.piece_map().items():
        if p.color == player:
            if b.is_pinned(player, s):
                found.add("pin")
            if (
                p.piece_type != 6
                and b.is_attacked_by(enemy, s)
                and not b.is_attacked_by(player, s)
            ):
                found.add("hanging piece")
            continue
        targets = [
            t
            for t in b.attacks(s)
            if b.color_at(t) == player and b.piece_type_at(t) > 1
        ]
        if len(targets) > 1:
            found.add("fork")
        if p.piece_type in (3, 4, 5):
            for t in targets:
                behind = chess.ray(s, t) & b.occupied & ~chess.BB_SQUARES[s]
                for u in chess.scan_forward(behind):
                    if (
                        b.color_at(u) == player
                        and chess.between(s, u) & b.occupied == chess.BB_SQUARES[t]
                    ):
                        if VALUE[b.piece_type_at(t)] > VALUE[b.piece_type_at(u)]:
                            found.add("skewer")
    return found


def contexts(b, pressure=False):
    color = b.turn
    count = b.legal_moves.count()
    complexity = (
        "complex" if count >= 35 else "restricted" if count < 15 else "ordinary"
    )
    keys = [
        phase(b),
        complexity,
        structure(b, color),
        "time trouble" if pressure else "normal time",
    ]
    if pressure:
        keys.append(complexity + " under pressure")
    return keys + sorted(threats(b, color))


def situations(b, player):
    keys = [side(player) + " · " + structure(b, player)]
    if b.root().fen() == chess.STARTING_FEN:
        for length in (1, 2, 4, 6, 8):
            if length <= len(b.move_stack):
                keys.append(
                    side(player) + " · " + b.root().variation_san(b.move_stack[:length])
                )
    if phase(b) == "endgame":
        keys.append(endgame(b))
    return keys


def score_game(data, player, result):
    value = 0.5 if result == "1/2-1/2" else float((result == "1-0") == player)
    data["games"] += 1
    data[{1: "wins", 0.5: "draws", 0: "losses"}[value]] += 1
    expected = 1 / (1 + 10 ** ((3000 - data["rating"]) / 400))
    data["rating"] = round(data["rating"] + 32 * (value - expected), 3)
    data["confidence"] = round(data["games"] / (data["games"] + 30), 3)
    return value


def classify(before, after, color):
    loss = max(0, (before - after) * (1 if color else -1))
    if (before if color else -before) >= 250 and (after if color else -after) < 75:
        return loss, "Missed win"
    return (
        loss,
        "Blunder"
        if loss >= 150
        else "Mistake"
        if loss >= 75
        else "Inaccuracy"
        if loss >= 35
        else "Good",
    )


def learn(profile, game, final=False):
    data = deepcopy(profile)
    player = game.color == "white"
    board = chess.Board(game.initial)
    seen = set()
    habits = Counter(data["habits"])
    for ply in game.moves:
        m = chess.Move.from_uci(ply.uci)
        if board.turn == player:
            left = (ply.white if player else ply.black) - game.inc
            pressure = game.base > 0 and left < min(30, game.base * 0.15)
            keys = set(contexts(board, pressure))
            capture = board.is_capture(m)
            habits["captures"] += int(capture)
            habits["recaptures"] += int(
                capture
                and bool(board.move_stack)
                and board.peek().to_square == m.to_square
            )
            habits["castles"] += int(board.is_castling(m))
            habits["checks"] += int(board.gives_check(m))
            habits["forcing"] += int(capture or board.gives_check(m))
            habits["quiet"] += int(not capture and not board.gives_check(m))
            habits["king moves"] += int(board.piece_type_at(m.from_square) == 6)
            if game.base:
                habits["timed moves"] += 1
                habits["clock used % total"] += round(100 * ply.seconds / game.base, 3)
            board.push(m)
            habits[structure(board, player)] += 1
            if ply.loss is not None:
                if ply.loss >= 75:
                    keys.update(threats(board, player))
                    if any(board.gives_check(reply) for reply in board.legal_moves):
                        keys.add("overlooked check")
                for key in sorted(keys):
                    row = data["contexts"].setdefault(
                        key, dict(n=0, errors=0, blunders=0, seconds=0)
                    )
                    row["n"] += 1
                    row["errors"] += int(ply.loss >= 75)
                    row["blunders"] += int(ply.loss >= 150)
                    row["seconds"] += round(ply.seconds, 3)
            data["moves"] += 1
            data["seconds"] += round(ply.seconds, 3)
        else:
            board.push(m)
        seen.update(situations(board, player))
    data["habits"] = dict(habits)
    if final:
        value = (
            0.5 if game.result == "1/2-1/2" else float((game.result == "1-0") == player)
        )
        for key in sorted(seen):
            row = data["results"].setdefault(key, dict(n=0, points=0))
            row["n"] += 1
            row["points"] += value
    return data


def risk(board, data, pressure):
    points = 0
    evidence = []
    for key in contexts(board, pressure):
        row = data["contexts"].get(key)
        if row:
            # Shrink sparse observations toward a 15% error rate.
            points += (row["errors"] - 0.15 * row["n"]) / (row["n"] + 6)
            evidence.append(key)
    for key in situations(board, board.turn):
        row = data["results"].get(key)
        if row:
            points += (0.5 * row["n"] - row["points"]) / (row["n"] + 4)
            evidence.append(key)
    return points, evidence


def choose(board, lines, profile, pressure=False, book=()):
    """lines use engine-relative centipawns. Keep original order for ties."""
    best = max(line["score"] for line in lines)
    candidates = []
    for line in lines:
        cp = line["score"]
        if (
            best - cp > MARGIN
            or (abs(best) >= 9000 and cp != best)
            or (best > 0 and cp <= 0)
        ):
            continue
        move = chess.Move.from_uci(line["uci"])
        board.push(move)
        try:
            if best > 0 and board.can_claim_draw():
                continue
            weight, why = risk(board, profile, pressure)
        finally:
            board.pop()
        if move in book:
            weight += 0.03
            why.append("book")
        candidates.append(
            dict(line, weight=round(weight - 0.006 * (best - cp), 5), evidence=why)
        )
    return (
        max(candidates, key=lambda c: c["weight"])
        if candidates
        else dict(max(lines, key=lambda x: x["score"]), weight=0, evidence=[])
    )


def accuracy(losses):
    return (
        round(100 * sum(math.exp(-x / 140) for x in losses) / len(losses), 1)
        if losses
        else None
    )
