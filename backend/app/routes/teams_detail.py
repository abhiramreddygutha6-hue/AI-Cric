from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, extract, func, or_, select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Delivery, Match, Player, Team
from app.services import sql_exprs as X
from app.services.franchises import former_names
from app.services.team_view import team_summary

router = APIRouter(tags=["teams"])


@router.get("/teams/{team_id}/profile")
def team_profile(team_id: int, season: int | None = None, db: Session = Depends(get_db)):
    team = db.get(Team, team_id)
    if not team:
        raise HTTPException(404, "team not found")
    cond = [or_(Match.team1_id == team_id, Match.team2_id == team_id)]
    if season:
        cond.append(extract("year", Match.match_date) == season)
    mids = select(Match.id).where(*cond)

    matches = [dict(r._mapping) for r in db.execute(
        select(Match.id, Match.match_date, Match.team1_id, Match.team2_id, Match.winner_id).where(*cond))]
    first_bat = dict(db.execute(select(Delivery.match_id, Delivery.batting_team_id).where(
        Delivery.innings == 1, Delivery.match_id.in_(mids)).distinct()).all())
    summary = team_summary(team_id, matches, first_bat)

    teams = dict(db.execute(select(Team.id, Team.name)).all())
    players = dict(db.execute(select(Player.id, Player.name)).all())
    for item in summary["vs_opponents"] + summary["form"]:
        item["opponent"] = teams.get(item["opponent_id"], "?")
    summary["vs_opponents"].sort(key=lambda v: v["played"], reverse=True)

    def per_over(rows):
        return {phase: round(runs * 6 / balls, 2) for phase, runs, balls in rows if phase and balls}

    batting = db.execute(select(Delivery.phase, func.sum(Delivery.runs_total), func.sum(X.legal_n)).where(
        Delivery.batting_team_id == team_id, Delivery.match_id.in_(mids)).group_by(Delivery.phase)).all()
    bowling = db.execute(select(Delivery.phase, func.sum(X.charged_runs), func.sum(X.legal_n)).where(
        Delivery.batting_team_id != team_id, Delivery.match_id.in_(mids)).group_by(Delivery.phase)).all()

    bat_top = db.execute(select(Delivery.batter_id, func.sum(Delivery.runs_batter), func.sum(X.faced_n)).where(
        Delivery.batting_team_id == team_id, Delivery.match_id.in_(mids)).group_by(Delivery.batter_id)
        .order_by(desc(func.sum(Delivery.runs_batter))).limit(5)).all()
    bowl_top = db.execute(select(Delivery.bowler_id, func.sum(X.bowler_wicket), func.sum(X.legal_n), func.sum(X.charged_runs)).where(
        Delivery.batting_team_id != team_id, Delivery.match_id.in_(mids)).group_by(Delivery.bowler_id)
        .order_by(desc(func.sum(X.bowler_wicket))).limit(5)).all()

    return {
        "team": {"id": team.id, "name": team.name}, "former_names": former_names(team.name), "season": season, **summary,
        "phases": {"batting_runs_per_over": per_over(batting), "bowling_runs_per_over": per_over(bowling)},
        "top_batters": [{"player_id": pid, "name": players.get(pid, "?"), "runs": int(runs or 0), "balls": int(balls or 0),
                         "strike_rate": round((runs or 0) * 100 / balls, 2) if balls else None} for pid, runs, balls in bat_top],
        "top_bowlers": [{"player_id": pid, "name": players.get(pid, "?"), "wickets": int(w or 0), "balls": int(b or 0),
                         "economy": round((r or 0) * 6 / b, 2) if b else None} for pid, w, b, r in bowl_top],
    }
