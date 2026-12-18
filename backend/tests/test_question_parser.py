import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from app.services.question_parser import parse_question


def test_top_bowlers_death():
    q = parse_question("Who are the best bowlers in the death overs?")
    assert q["kind"] == "bowlers" and q["phase"] == "death" and q["wants_top"] and q["tokens"] == []


def test_season_and_limit():
    q = parse_question("top 10 batters in 2023 powerplay")
    assert q["kind"] == "batters" and q["season"] == 2023 and q["phase"] == "powerplay" and q["limit"] == 10


def test_player_and_matchup_tokens():
    q = parse_question("How has V Kohli done against JJ Bumrah?")
    assert q["wants_matchup"] and q["tokens"] == ["kohli", "bumrah"]
    assert q["words"][2:4] == ["v", "kohli"]


def test_compare_player_phases():
    q = parse_question("Compare V Kohli's strike rate by phase.")
    assert q["kind"] == "batters" and q["tokens"] == ["kohli"]


def test_unrecognised():
    q = parse_question("hello there")
    assert not q["wants_top"] and q["kind"] is None and q["phase"] is None
