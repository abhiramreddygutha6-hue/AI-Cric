from collections import Counter
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Delivery, Player
from app.routes import rankings as R
from app.services import cache
from app.services import sql_exprs as X
from app.services.roles import average_positions, classify

router = APIRouter(tags=["roles"])


def _phase_balls(name):
    return func.sum(case((and_(X.LEGAL, Delivery.phase == name), 1), else_=0))


def _compute_roles(db):
    bowl = {r[0]: r[1:] for r in db.execute(
        select(Delivery.bowler_id, func.sum(X.legal_n), _phase_balls("powerplay"), _phase_balls("middle"), _phase_balls("death"))
        .group_by(Delivery.bowler_id))}
    bat = dict(db.execute(select(Delivery.batter_id, func.sum(X.faced_n)).group_by(Delivery.batter_id)).all())
    order = select(Delivery.match_id, Delivery.innings, Delivery.batter_id, Delivery.non_striker_id).order_by(
        Delivery.match_id, Delivery.innings, Delivery.over_no, Delivery.ball_no, Delivery.id)
    pos = average_positions(db.execute(order).all())
    out = {}
    for pid in set(bowl) | set(bat):
        b = bowl.get(pid, (0, 0, 0, 0))
        out[pid] = classify({"balls_faced": int(bat.get(pid) or 0), "balls_bowled": int(b[0] or 0),
                             "powerplay": int(b[1] or 0), "middle": int(b[2] or 0), "death": int(b[3] or 0),
                             "avg_position": pos.get(pid)})
    return out


def _roles(db):
    return cache.get_or_compute(("roles",), lambda: _compute_roles(db), ttl=3600)


@router.get("/roles")
def list_roles(kind: Literal["batter", "bowler", "all-rounder", "unclassified"] | None = Query(None, alias="type"),
               review: bool = False, search: str | None = None, limit: int = Query(100, ge=1, le=500),
               db: Session = Depends(get_db)):
    roles = _roles(db)
    names = dict(db.execute(select(Player.id, Player.name)).all())
    items = [{"player_id": pid, "name": names.get(pid, "?"), **r} for pid, r in roles.items()]
    counts = dict(Counter(i["type"] for i in items))
    counts["needs_review"] = sum(1 for i in items if i["needs_review"])
    if kind:
        items = [i for i in items if i["type"] == kind]
    if review:
        items = [i for i in items if i["needs_review"]]
    if search:
        items = [i for i in items if search.lower() in i["name"].lower()]
    items.sort(key=lambda i: i["balls_faced"] + i["balls_bowled"], reverse=True)
    return {"counts": counts, "players": items[:limit]}


@router.get("/players/{player_id}/profile")
def player_profile(player_id: int, db: Session = Depends(get_db)):
    player = db.get(Player, player_id)
    if not player:
        raise HTTPException(404, "player not found")
    bowlers = cache.get_or_compute(("bowlers", 120, None, None, None), lambda: R._bowlers(db, 120, None, None, None))
    batters = cache.get_or_compute(("batters", 120, None, None, None), lambda: R._batters(db, 120, None, None, None))
    find = lambda ranked: next((r for r in ranked if r["player_id"] == player_id), None)  # noqa: E731
    return {"player": {"id": player.id, "name": player.name}, "role": _roles(db).get(player_id),
            "bowling": find(bowlers), "batting": find(batters)}
