"""Build a full scorecard (batting card, bowling card, fall of wickets, over-by-over runs) from
ball rows. Pure Python, no database."""
from app.services.stats import BOWLER_WICKET_KINDS

NOT_OUT_KINDS = {"retired hurt", "retired not out"}


def dismissal_text(kind, bowler):
    return {
        "bowled": f"b {bowler}", "lbw": f"lbw b {bowler}", "caught": f"caught b {bowler}",
        "caught and bowled": f"c & b {bowler}", "stumped": f"stumped b {bowler}",
        "hit wicket": f"hit wicket b {bowler}",
    }.get(kind, kind)


def _rate(num, den, scale=1):
    return round(num * scale / den, 2) if den else None


def build_scorecard(rows, names, teams):
    """rows: dicts in ball order with innings, batting_team_id, over_no, bowler_id, batter_id,
    non_striker_id, runs_batter, runs_extras, runs_total, extra_type, is_wicket, wicket_kind, player_out_id."""
    by_inn = {}
    for r in rows:
        by_inn.setdefault(r["innings"], []).append(r)
    nm = lambda pid: names.get(pid, "?")  # noqa: E731
    result = []
    for inn in sorted(by_inn):
        rs = by_inn[inn]
        order, bat, out_text, bowl, bowl_order, fow = [], {}, {}, {}, [], []
        part, partnerships = {"runs": 0, "balls": 0, "players": []}, []
        per_over, over_legal = {}, {}
        total = wickets = legal = extras = 0
        for r in rs:
            b, ns, bw_id = r["batter_id"], r["non_striker_id"], r["bowler_id"]
            for pid in (b, ns):
                if pid is not None and pid not in order:
                    order.append(pid)
            s = bat.setdefault(b, {"runs": 0, "balls": 0, "fours": 0, "sixes": 0})
            s["runs"] += r["runs_batter"]
            if r["extra_type"] != "wides":
                s["balls"] += 1
                s["fours"] += r["runs_batter"] == 4
                s["sixes"] += r["runs_batter"] == 6
            total += r["runs_total"]
            extras += r["runs_extras"]
            is_legal = r["extra_type"] not in ("wides", "noballs")
            if is_legal:
                legal += 1
                over_legal[r["over_no"]] = over_legal.get(r["over_no"], 0) + 1
            for pid in (b, ns):
                if pid is not None and pid not in part["players"]:
                    part["players"].append(pid)
            part["runs"] += r["runs_total"]
            part["balls"] += is_legal
            if bw_id not in bowl_order:
                bowl_order.append(bw_id)
            w = bowl.setdefault(bw_id, {"balls": 0, "runs": 0, "wickets": 0, "dots": 0, "wides": 0, "no_balls": 0})
            cost = r["runs_batter"] + (r["runs_extras"] if r["extra_type"] in ("wides", "noballs") else 0)
            w["runs"] += cost
            if r["extra_type"] == "wides":
                w["wides"] += 1
            elif r["extra_type"] == "noballs":
                w["no_balls"] += 1
            else:
                w["balls"] += 1
                w["dots"] += cost == 0
            ov = per_over.setdefault(r["over_no"], {"runs": 0, "wickets": 0})
            ov["runs"] += r["runs_total"]
            if r["is_wicket"] and r["wicket_kind"] not in NOT_OUT_KINDS:
                wickets += 1
                ov["wickets"] += 1
                if r["wicket_kind"] in BOWLER_WICKET_KINDS:
                    w["wickets"] += 1
                out_text[r["player_out_id"]] = dismissal_text(r["wicket_kind"], nm(bw_id))
                fow.append({"wicket": wickets, "score": total, "player": nm(r["player_out_id"]),
                            "over": f"{r['over_no']}.{over_legal.get(r['over_no'], 0)}"})
                partnerships.append({"wicket": wickets, "players": [nm(x) for x in part["players"]],
                                     "runs": part["runs"], "balls": part["balls"], "unbroken": False})
                part = {"runs": 0, "balls": 0, "players": []}
        if part["balls"] or part["runs"]:
            partnerships.append({"wicket": wickets + 1, "players": [nm(x) for x in part["players"]],
                                 "runs": part["runs"], "balls": part["balls"], "unbroken": True})
        cum, over_stats = 0, []
        for o in sorted(per_over):
            cum += per_over[o]["runs"]
            over_stats.append({"over": o + 1, "runs": per_over[o]["runs"], "wickets": per_over[o]["wickets"], "cumulative": cum})
        result.append({
            "innings": inn, "batting_team": teams.get(rs[0]["batting_team_id"]),
            "total": total, "wickets": wickets, "overs": f"{legal // 6}.{legal % 6}", "extras": extras,
            "batting": [{"player_id": pid, "name": nm(pid), "out": out_text.get(pid, "not out"),
                         **(lambda s: {**s, "strike_rate": _rate(s["runs"], s["balls"], 100)})(
                             bat.get(pid, {"runs": 0, "balls": 0, "fours": 0, "sixes": 0}))} for pid in order],
            "bowling": [{"player_id": pid, "name": nm(pid), "overs": f"{bowl[pid]['balls'] // 6}.{bowl[pid]['balls'] % 6}",
                         "economy": _rate(bowl[pid]["runs"], bowl[pid]["balls"], 6), **bowl[pid]} for pid in bowl_order],
            "fall_of_wickets": fow, "partnerships": partnerships, "over_stats": over_stats,
        })
    return result
