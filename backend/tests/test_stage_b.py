import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
sys.path.insert(0, os.path.dirname(__file__))
from app.services.player_analytics import batting_form, runs_vs_average, strike_rate_by_ball
from app.services.scorecard_view import build_scorecard
from app.services.team_view import team_summary
from test_roles_scorecard import ball


def r(match, innings, date, runs, **kw):
    d = dict(match_id=match, innings=innings, match_date=date, batter_id=10, runs_batter=runs, extra_type=None,
             is_wicket=False, wicket_kind=None, player_out_id=None)
    d.update(kw)
    return d


def test_batting_form_rolling_average():
    rows = [r(1, 1, "2026-01-01", 10), r(1, 1, "2026-01-01", 20, is_wicket=True, wicket_kind="bowled", player_out_id=10),
            r(2, 1, "2026-01-05", 50), r(3, 1, "2026-01-09", 0, batter_id=99)]  # match 3: batting was someone else
    f = batting_form(rows, 10, window=2)
    assert [e["runs"] for e in f] == [30, 50] and f[0]["out"] and not f[1]["out"]
    assert [e["rolling_avg"] for e in f] == [30.0, 40.0] and f[0]["date"] == "2026-01-01"


def test_strike_rate_by_ball():
    rows = [r(1, 1, "d", 1) for _ in range(5)] + [r(1, 1, "d", 4)] + [r(1, 1, "d", 0, extra_type="wides")]
    out = {b["bucket"]: b for b in strike_rate_by_ball(rows, 10)}
    assert out["1-5"]["balls"] == 5 and out["1-5"]["strike_rate"] == 100.0
    assert out["6-10"]["balls"] == 1 and out["6-10"]["strike_rate"] == 400.0      # the wide is not a ball faced
    assert out["31+"]["strike_rate"] is None


def test_runs_vs_average():
    league = {"powerplay": {"balls": 600, "runs": 750}, "death": {"balls": 300, "runs": 450}}
    bowler = {"powerplay": {"balls": 60, "runs": 60}, "death": {"balls": 30, "runs": 55}}
    res = runs_vs_average(bowler, league, "bowling")        # expected 75 and 45 runs
    assert res["by_phase"] == {"powerplay": 15.0, "death": -10.0} and res["total"] == 5.0
    bat = runs_vs_average({"powerplay": {"balls": 40, "runs": 60}}, league, "batting")  # expected 50
    assert bat["by_phase"] == {"powerplay": 10.0}


def test_team_summary():
    ms = [dict(id=1, match_date="2026-01-01", team1_id=1, team2_id=2, winner_id=1),
          dict(id=2, match_date="2026-01-03", team1_id=2, team2_id=1, winner_id=2),
          dict(id=3, match_date="2026-01-05", team1_id=1, team2_id=3, winner_id=None),
          dict(id=4, match_date="2026-01-07", team1_id=2, team2_id=3, winner_id=2)]
    s = team_summary(1, ms, {1: 1, 2: 2, 3: 1})
    assert (s["played"], s["won"], s["lost"], s["no_result"], s["win_pct"]) == (3, 1, 1, 1, 33.3)
    assert s["batting_first"] == {"played": 2, "won": 1, "win_pct": 50.0} and s["chasing"]["played"] == 1
    assert [f["result"] for f in s["form"]] == ["W", "L", "NR"]
    assert {v["opponent_id"]: v["played"] for v in s["vs_opponents"]} == {2: 2, 3: 1}


def test_partnerships():
    rows = [ball(0, runs_batter=1), ball(0, runs_extras=1, extra_type="wides"), ball(0, runs_batter=4),
            ball(0, is_wicket=True, wicket_kind="bowled", player_out_id=10), ball(0, batter_id=12, runs_batter=2),
            ball(0, batter_id=12), ball(0, batter_id=12), ball(1, batter_id=12, bowler_id=101, runs_batter=1)]
    names = {10: "A Bat", 11: "B Bat", 12: "C Bat", 100: "D Bowl", 101: "E Bowl"}
    parts = build_scorecard(rows, names, {1: "Team X"})[0]["partnerships"]
    assert parts == [{"wicket": 1, "players": ["A Bat", "B Bat"], "runs": 6, "balls": 3, "unbroken": False},
                     {"wicket": 2, "players": ["C Bat", "B Bat"], "runs": 3, "balls": 4, "unbroken": True}]
