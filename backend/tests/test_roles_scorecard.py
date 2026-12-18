import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from app.services.roles import average_positions, batting_role, bowling_role, classify
from app.services.scorecard_view import build_scorecard


def p(**kw):
    d = dict(balls_faced=0, balls_bowled=0, avg_position=None, powerplay=0, middle=0, death=0)
    d.update(kw)
    return d


def test_classify_types():
    assert classify(p(balls_faced=400))["type"] == "batter"
    assert classify(p(balls_faced=20, balls_bowled=500))["type"] == "bowler"
    a = classify(p(balls_faced=400, balls_bowled=400, avg_position=4.5))
    assert a["type"] == "all-rounder" and a["label"] == "Batting all-rounder" and not a["needs_review"]
    assert classify(p(balls_faced=400, balls_bowled=400, avg_position=8))["label"] == "Bowling all-rounder"
    assert classify(p(balls_faced=30, balls_bowled=10))["type"] == "unclassified"


def test_review_flags():
    borderline = classify(p(balls_faced=200, balls_bowled=200, avg_position=7))
    assert borderline["type"] == "all-rounder" and borderline["needs_review"]
    batter_who_bowls = classify(p(balls_faced=500, balls_bowled=120))
    assert batter_who_bowls["type"] == "batter" and batter_who_bowls["needs_review"]


def test_roles_by_usage():
    assert [batting_role(x) for x in (1.5, 3, 5, 8, None)] == ["opener", "top order", "middle order", "lower order", None]
    assert bowling_role(100, 50, 50) == "new-ball bowler"
    assert bowling_role(20, 80, 100) == "death specialist"
    assert bowling_role(30, 140, 30) == "middle-overs bowler" and bowling_role(0, 0, 0) is None


def test_average_positions():
    rows = [(1, 1, 10, 11), (1, 1, 10, 11), (1, 1, 12, 11), (1, 2, 20, 21), (2, 1, 12, 13)]
    pos = average_positions(rows)
    assert pos[10] == 1.0 and pos[11] == 2.0 and pos[20] == 1.0 and pos[12] == 2.0 and pos[13] == 2.0


def ball(over, **kw):
    d = dict(innings=1, batting_team_id=1, over_no=over, ball_no=1, bowler_id=100, batter_id=10, non_striker_id=11,
             runs_batter=0, runs_extras=0, extra_type=None, is_wicket=False, wicket_kind=None, player_out_id=None)
    d.update(kw)
    d["runs_total"] = d["runs_batter"] + d["runs_extras"]
    return d


def test_scorecard():
    rows = [
        ball(0, runs_batter=1),
        ball(0, runs_extras=1, extra_type="wides"),
        ball(0, runs_batter=4),
        ball(0, is_wicket=True, wicket_kind="bowled", player_out_id=10),
        ball(0, batter_id=12, runs_batter=2),
        ball(0, batter_id=12),
        ball(0, batter_id=12),
        ball(1, batter_id=12, bowler_id=101, runs_batter=1),
    ]
    names = {10: "A Bat", 11: "B Bat", 12: "C Bat", 100: "D Bowl", 101: "E Bowl"}
    inn = build_scorecard(rows, names, {1: "Team X"})[0]
    assert inn["total"] == 9 and inn["wickets"] == 1 and inn["extras"] == 1 and inn["overs"] == "1.1"
    assert inn["batting_team"] == "Team X" and [b["player_id"] for b in inn["batting"]] == [10, 11, 12]
    a, b, c = inn["batting"]
    assert (a["runs"], a["balls"], a["fours"], a["out"]) == (5, 3, 1, "b D Bowl")
    assert (b["runs"], b["balls"], b["out"]) == (0, 0, "not out") and (c["runs"], c["balls"]) == (3, 4)
    d = inn["bowling"][0]
    assert (d["overs"], d["runs"], d["wickets"], d["dots"], d["wides"], d["economy"]) == ("1.0", 8, 1, 3, 1, 8.0)
    assert inn["fall_of_wickets"] == [{"wicket": 1, "score": 6, "player": "A Bat", "over": "0.3"}]
    assert inn["over_stats"] == [{"over": 1, "runs": 8, "wickets": 1, "cumulative": 8},
                                 {"over": 2, "runs": 1, "wickets": 0, "cumulative": 9}]
