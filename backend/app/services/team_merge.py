"""Merge teams that are the same franchise under an older name (see services/franchises.py)."""
from sqlalchemy import select, update
from app.models import Delivery, Match, MatchPlayer, Team
from app.services.franchises import CANONICAL


def merge_known_renames(db):
    """Move matches, deliveries and squads from each old name to the current one, then remove the old team.
    Returns a list of what was done. The caller commits. Safe to run repeatedly."""
    teams = {t.name: t for t in db.scalars(select(Team))}
    done = []
    for old_name, new_name in CANONICAL.items():
        old = teams.get(old_name)
        if old is None:
            continue
        new = teams.get(new_name)
        if new is None:  # only the old name exists in the data: just rename it
            old.name = new_name
            teams[new_name] = teams.pop(old_name)
            done.append(f"renamed {old_name} to {new_name}")
            continue
        db.execute(update(Match).where(Match.team1_id == old.id).values(team1_id=new.id))
        db.execute(update(Match).where(Match.team2_id == old.id).values(team2_id=new.id))
        db.execute(update(Match).where(Match.winner_id == old.id).values(winner_id=new.id))
        db.execute(update(Delivery).where(Delivery.batting_team_id == old.id).values(batting_team_id=new.id))
        db.execute(update(MatchPlayer).where(MatchPlayer.team_id == old.id).values(team_id=new.id))
        db.delete(old)
        teams.pop(old_name)
        done.append(f"merged {old_name} into {new_name}")
    return done
