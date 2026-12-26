"""Check the published records independently of the engine search."""

import json
from pathlib import Path

import chess
import pytest


@pytest.mark.parametrize("version", ["", "-v2", "-v3"])
@pytest.mark.parametrize("frequency", ["", "-frequent"])
def test_pairing_and_results(version, frequency):
    path = (
        Path(__file__).resolve().parents[1]
        / "docs"
        / f"benchmark{version}{frequency}.json"
    )
    data = json.loads(path.read_text())
    rows = data["trials"]
    assert len(rows) == data["pairs"] * 2
    for offset, (plain, adaptive) in enumerate(zip(rows[::2], rows[1::2])):
        assert plain["pair"] == adaptive["pair"] == data.get("start", 0) + offset
        assert plain["simulated_color"] == adaptive["simulated_color"]
        assert plain["style"] == adaptive["style"]
        assert not plain["adaptive"] and plain["changed"] == 0 and adaptive["adaptive"]
        for row in (plain, adaptive):
            board = chess.Board()
            for uci in row["moves"].split():
                board.push_uci(uci)
            assert board.ply() == row["plies"] <= data["cap"]
            outcome = board.outcome(claim_draw=True)
            if outcome is None:
                assert board.ply() == data["cap"]
                expected = "unfinished"
            elif outcome.winner is None:
                expected = "draw"
            else:
                human = row["simulated_color"] == "white"
                expected = "loss" if outcome.winner == human else "win"
            assert expected == row["outcome"]
