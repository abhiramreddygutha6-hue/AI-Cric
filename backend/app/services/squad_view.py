"""Squad and team-history views built from (player, match) pairs. Pure Python, no database."""


def build_squad(pairs, years, names, runs, wickets, roles):
    """pairs: (player_id, match_id) for every match a player was in the team's XI or batted or bowled for it.
    years: {match_id: year}. runs / wickets: totals for this team only."""
    by = {}
    for pid, mid in pairs:
        e = by.setdefault(pid, {"matches": set(), "seasons": set()})
        e["matches"].add(mid)
        if years.get(mid):
            e["seasons"].add(int(years[mid]))
    out = [{"player_id": pid, "name": names.get(pid, "?"), "matches": len(e["matches"]), "seasons": sorted(e["seasons"]),
            "runs": int(runs.get(pid) or 0), "wickets": int(wickets.get(pid) or 0), "role": (roles.get(pid) or {}).get("label")}
           for pid, e in by.items()]
    out.sort(key=lambda p: (-p["matches"], p["name"]))
    return out


def team_history(pairs, years, team_names):
    """pairs: (team_id, match_id) for one player. Returns the teams they played for, with seasons."""
    by = {}
    for tid, mid in pairs:
        e = by.setdefault(tid, {"matches": set(), "seasons": set()})
        e["matches"].add(mid)
        if years.get(mid):
            e["seasons"].add(int(years[mid]))
    out = [{"team_id": tid, "team": team_names.get(tid, "?"), "matches": len(e["matches"]), "seasons": sorted(e["seasons"])}
           for tid, e in by.items()]
    out.sort(key=lambda t: (-t["matches"], t["team"]))
    return out


def merge_auction_squad(played, auction, names, roles, overseas):
    """played: rows from build_squad. auction: (player_id, is_overseas, captain, price_cr, acquired) for the published squad.
    Players in the squad who never played get 0 matches; players who played but are not in the list are marked in_squad False."""
    by_id = {p["player_id"]: p for p in played}
    out, seen = [], set()
    for pid, flag, captain, price, acquired in auction:
        seen.add(pid)
        base = by_id.get(pid) or {"player_id": pid, "name": names.get(pid, "?"), "matches": 0, "seasons": [], "runs": 0,
                                  "wickets": 0, "role": (roles.get(pid) or {}).get("label")}
        out.append({**base, "in_squad": True, "overseas": flag if flag is not None else overseas.get(pid),
                    "captain": bool(captain), "price_cr": price, "acquired": acquired})
    for p in played:
        if p["player_id"] not in seen:
            out.append({**p, "in_squad": False, "overseas": overseas.get(p["player_id"]), "captain": False,
                        "price_cr": None, "acquired": None})
    out.sort(key=lambda p: (not p["in_squad"], -p["matches"], p["name"]))
    return out
