"""Team record, form and splits from match rows. Pure Python, no database."""


def _pct(won, played):
    return round(100 * won / played, 1) if played else None


def team_summary(team_id, matches, first_bat):
    """matches: dicts with id, match_date, team1_id, team2_id, winner_id.
    first_bat: {match_id: id of the team that batted first}."""
    played = won = lost = no_result = 0
    bf, ch, vs, form = {"played": 0, "won": 0}, {"played": 0, "won": 0}, {}, []
    for m in sorted(matches, key=lambda m: (str(m["match_date"] or ""), m["id"])):
        if team_id not in (m["team1_id"], m["team2_id"]):
            continue
        opp = m["team2_id"] if m["team1_id"] == team_id else m["team1_id"]
        won_it = m["winner_id"] == team_id
        lost_it = m["winner_id"] is not None and not won_it
        played += 1
        won += won_it
        lost += lost_it
        no_result += m["winner_id"] is None
        if m["id"] in first_bat:
            side = bf if first_bat[m["id"]] == team_id else ch
            side["played"] += 1
            side["won"] += won_it
        v = vs.setdefault(opp, {"played": 0, "won": 0})
        v["played"] += 1
        v["won"] += won_it
        form.append({"match_id": m["id"], "date": str(m["match_date"]) if m["match_date"] else None,
                     "opponent_id": opp, "result": "W" if won_it else "L" if lost_it else "NR"})
    for side in (bf, ch):
        side["win_pct"] = _pct(side["won"], side["played"])
    return {"played": played, "won": won, "lost": lost, "no_result": no_result, "win_pct": _pct(won, played),
            "batting_first": bf, "chasing": ch, "form": form[-10:],
            "vs_opponents": [{"opponent_id": k, **v, "win_pct": _pct(v["won"], v["played"])} for k, v in vs.items()]}
