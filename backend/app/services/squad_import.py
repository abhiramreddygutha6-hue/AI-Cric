"""Save squad lists into the database, matching names to existing players."""
import csv
import os

from sqlalchemy import delete, select

from app.models import Player, SeasonSquad, Team
from app.services.franchises import canonical_team
from app.services.squad_match import Index, normalize, scorecard_style


def load_aliases(path):
    """data/squad_aliases.csv: squad_name,player_name -> {normalized squad name: player name}"""
    if not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        return {normalize(r["squad_name"]): r["player_name"] for r in csv.DictReader(f) if r.get("squad_name") and r.get("player_name")}


def import_squads(db, blocks, aliases=None, create_missing=True):
    """Replaces the squad of every (season, team) in blocks. The caller commits. Returns a report dict."""
    aliases = aliases or {}
    players = db.scalars(select(Player)).all()
    index = Index(players)
    by_id = {p.id: p for p in players}
    teams = {t.name: t for t in db.scalars(select(Team))}
    report = {"squads": 0, "entries": 0, "matched": 0, "created": [], "ambiguous": [], "similar": {}}
    for block in blocks:
        team_name = canonical_team(block["team"])
        team = teams.get(team_name)
        if team is None:
            team = Team(name=team_name)
            db.add(team)
            db.flush()
            teams[team_name] = team
        db.execute(delete(SeasonSquad).where(SeasonSquad.season == block["season"], SeasonSquad.team_id == team.id))
        trust_marks = any(e["overseas"] for e in block["players"])  # the list uses * marks, so no mark means Indian
        seen = set()
        for e in block["players"]:
            lookup = aliases.get(normalize(e["name"]), e["name"])
            pid, how = index.match(lookup)
            if pid is None and how == "ambiguous":
                report["ambiguous"].append(f"{e['name']} ({block['team']} {block['season']})")
                continue
            if pid is None:
                if not create_missing:
                    continue
                sims = index.similar(e["name"])
                p = Player(name=e["name"], short_name=scorecard_style(e["name"]))
                db.add(p)
                db.flush()
                index.add(p)
                by_id[p.id] = p
                pid = p.id
                report["created"].append(e["name"])
                if sims:
                    report["similar"][e["name"]] = sims
            else:
                report["matched"] += 1
            if pid in seen:
                continue
            seen.add(pid)
            flag = True if e["overseas"] else (False if trust_marks else None)
            db.add(SeasonSquad(season=block["season"], team_id=team.id, player_id=pid, is_overseas=flag,
                               captain=e["captain"], price_cr=e["price_cr"], acquired=e["acquired"]))
            player = by_id[pid]
            if flag is True:
                player.is_overseas = True
            elif flag is False and player.is_overseas is None:
                player.is_overseas = False
            report["entries"] += 1
        report["squads"] += 1
    return report
