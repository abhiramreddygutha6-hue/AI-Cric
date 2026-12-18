from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Delivery, Match, Player
from app.routes import rankings as R
from app.routes.roles import _roles
from app.routes.stats import _fetch
from app.services import cache
from app.services import sql_exprs as X
from app.services.player_analytics import batting_form, runs_vs_average, strike_rate_by_ball
from app.services.stats import batting_stats, bowling_stats, group_by_phase

router = APIRouter(tags=["analytics"])


def _player(db, pid):
    p = db.get(Player, pid)
    if not p:
        raise HTTPException(404, f"player {pid} not found")
    return p


def _ids(text, limit):
    out = [int(x) for x in text.split(",") if x.strip().isdigit()][:limit]
    if not out:
        raise HTTPException(400, "give at least one player id, separated by commas")
    return out


@router.get("/players/{player_id}/form")
def player_form(player_id: int, window: int = Query(10, ge=2, le=30), db: Session = Depends(get_db)):
    _player(db, player_id)
    stmt = (select(Delivery.match_id, Delivery.innings, Match.match_date, Delivery.batter_id, Delivery.runs_batter,
                   Delivery.extra_type, Delivery.is_wicket, Delivery.wicket_kind, Delivery.player_out_id)
            .join(Match, Match.id == Delivery.match_id)
            .where(or_(Delivery.batter_id == player_id, Delivery.player_out_id == player_id)))
    return {"window": window, "innings": batting_form([dict(r._mapping) for r in db.execute(stmt)], player_id, window)}


@router.get("/players/{player_id}/by-ball")
def player_by_ball(player_id: int, db: Session = Depends(get_db)):
    _player(db, player_id)
    stmt = (select(Delivery.match_id, Delivery.innings, Delivery.batter_id, Delivery.runs_batter, Delivery.extra_type)
            .where(Delivery.batter_id == player_id)
            .order_by(Delivery.match_id, Delivery.innings, Delivery.over_no, Delivery.ball_no, Delivery.id))
    return {"buckets": strike_rate_by_ball([dict(r._mapping) for r in db.execute(stmt)], player_id)}


def _league(db):
    def compute():
        def grab(stmt):
            return {ph: {"balls": int(b or 0), "runs": int(r or 0)} for ph, b, r in db.execute(stmt) if ph}
        return {
            "bowling": grab(select(Delivery.phase, func.sum(X.legal_n), func.sum(X.charged_runs)).group_by(Delivery.phase)),
            "batting": grab(select(Delivery.phase, func.sum(X.faced_n), func.sum(Delivery.runs_batter)).group_by(Delivery.phase)),
        }
    return cache.get_or_compute(("league_phases",), compute, ttl=3600)


@router.get("/players/{player_id}/context")
def player_context(player_id: int, db: Session = Depends(get_db)):
    """Runs above (batting) or saved (bowling) compared with an average player in the same phases."""
    _player(db, player_id)
    league = _league(db)
    out = {}
    for who, kind in (("bowler", "bowling"), ("batter", "batting")):
        rows = _fetch(db, who, player_id, None, None, None)
        stats = bowling_stats if who == "bowler" else (lambda g: batting_stats(g, player_id))
        phases = {ph: {"balls": s["balls"], "runs": s["runs"]} for ph, s in ((k, stats(g)) for k, g in group_by_phase(rows).items())}
        out[kind] = runs_vs_average(phases, league[kind], kind) if any(p["balls"] for p in phases.values()) else None
    return out


@router.get("/compare")
def compare(ids: str = Query(..., description="player ids separated by commas, up to 4"), db: Session = Depends(get_db)):
    pids = _ids(ids, 4)
    roles = _roles(db)
    bowlers = cache.get_or_compute(("bowlers", 120, None, None, None), lambda: R._bowlers(db, 120, None, None, None))
    batters = cache.get_or_compute(("batters", 120, None, None, None), lambda: R._batters(db, 120, None, None, None))
    find = lambda ranked, pid: next((r for r in ranked if r["player_id"] == pid), None)  # noqa: E731
    out = []
    for pid in pids:
        p = _player(db, pid)
        bat = batting_stats(_fetch(db, "batter", pid, None, None, None), pid)
        bowl = bowling_stats(_fetch(db, "bowler", pid, None, None, None))
        out.append({"player": {"id": p.id, "name": p.name}, "role": roles.get(pid),
                    "batting": bat if bat["balls"] else None, "bowling": bowl if bowl["balls"] else None,
                    "batting_rank": find(batters, pid), "bowling_rank": find(bowlers, pid)})
    return {"players": out}


@router.get("/matchups/matrix")
def matchup_matrix(bowler_ids: str, batter_ids: str, db: Session = Depends(get_db)):
    bw, bt = _ids(bowler_ids, 10), _ids(batter_ids, 10)
    stmt = (select(Delivery.bowler_id, Delivery.batter_id, func.sum(X.faced_n), func.sum(Delivery.runs_batter), func.sum(X.bowler_wicket))
            .where(Delivery.bowler_id.in_(bw), Delivery.batter_id.in_(bt)).group_by(Delivery.bowler_id, Delivery.batter_id))
    cells = [{"bowler_id": b, "batter_id": t, "balls": int(n or 0), "runs": int(r or 0), "dismissals": int(w or 0),
              "strike_rate": round((r or 0) * 100 / n, 1) if n else None} for b, t, n, r, w in db.execute(stmt)]
    names = dict(db.execute(select(Player.id, Player.name)).all())
    return {"bowlers": [{"id": i, "name": names.get(i, "?")} for i in bw],
            "batters": [{"id": i, "name": names.get(i, "?")} for i in bt], "cells": cells}
