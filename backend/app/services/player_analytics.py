"""Form, strike rate by balls faced, and context-adjusted runs. Pure Python, no database."""
from app.services.stats import NOT_A_DISMISSAL, _div

BUCKETS = [(1, 5), (6, 10), (11, 15), (16, 20), (21, 30), (31, None)]


def batting_form(rows, player_id, window=10):
    """One entry per innings the player batted, oldest first, with the average runs over the last `window` innings.
    rows need match_id, innings, match_date, batter_id, runs_batter, extra_type, is_wicket, wicket_kind, player_out_id."""
    inns = {}
    for r in rows:
        e = inns.setdefault((r["match_id"], r["innings"]), {"match_id": r["match_id"], "innings": r["innings"],
                            "date": r["match_date"], "runs": 0, "balls": 0, "out": False, "batted": False})
        if r["batter_id"] == player_id:
            e["batted"] = True
            e["runs"] += r["runs_batter"]
            if r["extra_type"] != "wides":
                e["balls"] += 1
        if r["player_out_id"] == player_id and r["is_wicket"] and r["wicket_kind"] not in NOT_A_DISMISSAL:
            e["batted"] = e["out"] = True
    items = sorted((e for e in inns.values() if e["batted"]), key=lambda e: (str(e["date"] or ""), e["match_id"], e["innings"]))
    for i, e in enumerate(items):
        recent = items[max(0, i - window + 1): i + 1]
        e["rolling_avg"] = round(sum(x["runs"] for x in recent) / len(recent), 2)
        e["date"] = str(e["date"]) if e["date"] else None
        del e["batted"]
    return items


def _bucket(n):
    for lo, hi in BUCKETS:
        if n >= lo and (hi is None or n <= hi):
            return f"{lo}-{hi}" if hi else f"{lo}+"


def strike_rate_by_ball(rows, player_id):
    """rows must be in ball order (match, innings, over, ball). Strike rate by how many balls the batter has faced."""
    labels = [f"{lo}-{hi}" if hi else f"{lo}+" for lo, hi in BUCKETS]
    sums = {k: [0, 0] for k in labels}
    faced = {}
    for r in rows:
        if r["batter_id"] != player_id or r["extra_type"] == "wides":
            continue
        key = (r["match_id"], r["innings"])
        faced[key] = faced.get(key, 0) + 1
        s = sums[_bucket(faced[key])]
        s[0] += r["runs_batter"]
        s[1] += 1
    return [{"bucket": k, "balls": sums[k][1], "runs": sums[k][0], "strike_rate": _div(sums[k][0], sums[k][1], 100)} for k in labels]


def runs_vs_average(player_phases, league_phases, kind):
    """player_phases / league_phases: {phase: {balls, runs}}. Bowling returns runs saved compared with an average
    bowler in the same phase; batting returns runs scored above an average batter facing the same balls."""
    by_phase, total = {}, 0.0
    for phase, p in player_phases.items():
        lg = league_phases.get(phase)
        if not lg or not lg["balls"] or not p["balls"]:
            continue
        expected = lg["runs"] / lg["balls"] * p["balls"]
        diff = (expected - p["runs"]) if kind == "bowling" else (p["runs"] - expected)
        by_phase[phase] = round(diff, 1)
        total += diff
    return {"by_phase": by_phase, "total": round(total, 1)}
