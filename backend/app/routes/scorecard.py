from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Delivery, Match, Player, Team
from app.services.scorecard_view import build_scorecard

router = APIRouter(tags=["matches"])

COLUMNS = (Delivery.innings, Delivery.batting_team_id, Delivery.over_no, Delivery.ball_no, Delivery.bowler_id,
           Delivery.batter_id, Delivery.non_striker_id, Delivery.runs_batter, Delivery.runs_extras,
           Delivery.runs_total, Delivery.extra_type, Delivery.is_wicket, Delivery.wicket_kind, Delivery.player_out_id)


@router.get("/matches/{match_id}/scorecard")
def scorecard(match_id: int, db: Session = Depends(get_db)):
    if not db.get(Match, match_id):
        raise HTTPException(404, "match not found")
    stmt = select(*COLUMNS).where(Delivery.match_id == match_id).order_by(
        Delivery.innings, Delivery.over_no, Delivery.ball_no, Delivery.id)
    rows = [dict(r._mapping) for r in db.execute(stmt)]
    names = dict(db.execute(select(Player.id, Player.name)).all())
    teams = dict(db.execute(select(Team.id, Team.name)).all())
    return {"match_id": match_id, "innings": build_scorecard(rows, names, teams)}
