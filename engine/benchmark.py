"""Paired pilot, human substitutes intentionally err in difficult positions."""

import argparse
import json
import random

import chess
import chess.engine

from engine import uci
from engine.profile import MODEL, choose, contexts, empty


def run(engine, pairs, nodes, cap, frequent, start, model):
    trials = []
    limit = chess.engine.Limit(nodes=nodes)
    for seed in range(start, start + pairs):
        style = ("complex", "fork", "back rank", "hanging piece")[seed % 4]
        profile = empty()
        profile["contexts"][style] = dict(n=30, errors=22)
        player = (seed // 4) % 2 == 0
        for adaptive in (False, True):
            engine.configure({"Clear Hash": None})
            rng = random.Random(seed)
            board = chess.Board()
            changed = 0
            for _ in range(cap):
                if board.is_game_over(claim_draw=True):
                    break
                lines = uci.analyse(engine, board, limit, 3)
                pick = lines[0]
                if board.turn == player:
                    # Same deterministic simulated opponent for each half of a pair.
                    probability = (
                        (0.85 if frequent else 0.24)
                        if style in contexts(board)
                        else (0.22 if frequent else 0.03)
                    )
                    if rng.random() < probability:
                        pick = lines[-1]
                elif adaptive:
                    pick = choose(board, lines, profile, model=model)
                    changed += int(pick["uci"] != lines[0]["uci"])
                board.push_uci(pick["uci"])
            result = board.result(claim_draw=True)
            outcome = (
                "unfinished"
                if result == "*"
                else "draw"
                if result == "1/2-1/2"
                else "win"
                if (result == "1-0") != player
                else "loss"
            )
            row = dict(
                pair=seed,
                style=style,
                simulated_color="white" if player else "black",
                adaptive=adaptive,
                changed=changed,
                plies=board.ply(),
                outcome=outcome,
                moves=" ".join(m.uci() for m in board.move_stack),
            )
            trials.append(row)
            print(seed, style, adaptive, outcome, changed, flush=True)
    return trials


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--pairs", type=int, default=8)
    p.add_argument("--nodes", type=int, default=3000)
    p.add_argument("--cap", type=int, default=200)
    p.add_argument("--frequent", action="store_true")
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--model", choices=("profile-1", "profile-2", MODEL), default=MODEL)
    args = p.parse_args()
    with uci.process(
        {"Threads": 1, "Hash": 32, "Skill Level": 20, "UCI_LimitStrength": False}
    ) as engine:
        results = dict(
            engine=engine.id["name"],
            **vars(args),
            trials=run(engine, **vars(args)),
        )
    suffix = "-frequent" if args.frequent else ""
    with open(f"docs/benchmark-v{args.model[-1]}{suffix}.json", "w") as f:
        json.dump(results, f, indent=2)
