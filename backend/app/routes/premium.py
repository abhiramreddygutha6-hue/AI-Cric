import time
from collections import deque
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import extract, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Delivery, Match, Player, Team, Tournament, Video, WaitlistEntry
from app.services import cache, sql_exprs as X

router = APIRouter(tags=["premium"])
_waitlist_requests: dict[str, deque[float]] = {}


class WaitlistIn(BaseModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@router.post("/waitlist")
def join_waitlist(body: WaitlistIn, request: Request, db: Session = Depends(get_db)):
    now = time.monotonic()
    key = request.client.host if request.client else "unknown"
    bucket = _waitlist_requests.setdefault(key, deque())
    while bucket and now - bucket[0] > 60:
        bucket.popleft()
    if len(bucket) >= 20:
        raise HTTPException(429, "Too many waitlist submissions. Please try again later.")
    bucket.append(now)

    existing = db.scalar(select(WaitlistEntry).where(WaitlistEntry.email == body.email.lower()))
    if existing:
        return {"joined": True, "message": "You are already on the Premium waitlist."}
    db.add(WaitlistEntry(email=body.email.lower()))
    db.commit()
    return {"joined": True, "message": "Thanks. We will notify you when Premium is available."}


@router.get("/records")
def records(limit: int = Query(10, ge=1, le=50), db: Session = Depends(get_db)):
    run_rows = db.execute(
        select(Delivery.batter_id, func.sum(Delivery.runs_batter))
        .group_by(Delivery.batter_id)
        .order_by(func.sum(Delivery.runs_batter).desc())
        .limit(limit)
    ).all()
    wicket_total = func.sum(X.bowler_wicket)
    wicket_rows = db.execute(
        select(
            Delivery.bowler_id,
            wicket_total,
            func.count(func.distinct(Delivery.match_id)),
            func.sum(X.charged_runs),
            func.sum(X.legal_n),
        )
        .where(Delivery.bowler_id.is_not(None))
        .group_by(Delivery.bowler_id)
        .having(wicket_total > 0)
        .order_by(wicket_total.desc(), Delivery.bowler_id.asc())
        .limit(limit)
    ).all()
    names = dict(db.execute(select(Player.id, Player.name)).all())
    return {
        "top_run_scorers": [
            {"player_id": player_id, "name": names.get(player_id, "?"), "runs": int(runs or 0)}
            for player_id, runs in run_rows
        ],
        "top_wicket_takers": [
            {
                "player_id": player_id,
                "name": names.get(player_id, "?"),
                "wickets": int(wickets or 0),
                "matches_played": int(matches_played or 0),
                "average": round(float(runs_conceded or 0) / wickets, 2) if wickets else None,
                "economy": round(float(runs_conceded or 0) * 6 / legal_balls, 2) if legal_balls else None,
                "strike_rate": round(float(legal_balls or 0) / wickets, 2) if wickets else None,
            }
            for player_id, wickets, matches_played, runs_conceded, legal_balls in wicket_rows
        ],
    }


@router.get("/fantasy/picks")
def fantasy_picks(limit: int = Query(10, ge=1, le=30), db: Session = Depends(get_db)):
    batter_rows = db.execute(
        select(Delivery.batter_id, func.sum(Delivery.runs_batter), func.count(Delivery.id))
        .group_by(Delivery.batter_id)
        .having(func.count(Delivery.id) >= 10)
        .order_by((func.sum(Delivery.runs_batter) * 100.0 / func.count(Delivery.id)).desc())
        .limit(limit)
    ).all()
    bowler_wickets = func.sum(X.bowler_wicket)
    bowler_balls = func.sum(X.legal_n)
    bowler_rows = db.execute(
        select(Delivery.bowler_id, bowler_wickets, bowler_balls)
        .where(Delivery.bowler_id.is_not(None))
        .group_by(Delivery.bowler_id)
        .having(bowler_balls >= 10)
        .order_by((bowler_wickets * 100.0 / bowler_balls).desc(), Delivery.bowler_id.asc())
        .limit(limit)
    ).all()
    names = dict(db.execute(select(Player.id, Player.name)).all())
    return {
        "batter_picks": [
            {
                "player_id": player_id,
                "name": names.get(player_id, "?"),
                "runs": int(runs or 0),
                "balls": int(balls or 0),
                "runs_per_ball": round(float(runs or 0) * 100.0 / max(1, balls), 1),
            }
            for player_id, runs, balls in batter_rows
        ],
        "bowler_picks": [
            {
                "player_id": player_id,
                "name": names.get(player_id, "?"),
                "wickets": int(wickets or 0),
                "balls": int(balls or 0),
                "wickets_per_ball": round(float(wickets or 0) * 100.0 / max(1, balls), 1),
            }
            for player_id, wickets, balls in bowler_rows
        ],
        "note": "Insights from imported historical deliveries, not guarantees.",
    }


@router.get("/predict")
def predict_match(
    team1_id: int = Query(...),
    team2_id: int = Query(...),
    venue: str | None = None,
    match_type: Literal["T20", "ODI", "Test"] | None = None,
    db: Session = Depends(get_db),
):
    teams = {team.id: team.name for team in db.scalars(select(Team)).all()}
    if team1_id not in teams or team2_id not in teams:
        raise HTTPException(404, "One or both teams were not found.")
    if team1_id == team2_id:
        raise HTTPException(400, "Choose two different teams.")

    wins = {}
    team_totals = {}
    team_recent = {}
    h2h_total = 0
    h2h_wins = {team1_id: 0, team2_id: 0}
    venue_h2h_total = 0
    venue_h2h_wins = {team1_id: 0, team2_id: 0}
    matches = db.scalars(
        select(Match).where(
            ((Match.team1_id == team1_id) & (Match.team2_id == team2_id))
            | ((Match.team1_id == team2_id) & (Match.team2_id == team1_id))
        )
    ).all()
    for match in matches:
        if match.winner_id in h2h_wins:
            h2h_wins[match.winner_id] += 1
            h2h_total += 1
            if venue and match.venue and venue.strip().lower() in match.venue.lower():
                venue_h2h_wins[match.winner_id] += 1
                venue_h2h_total += 1

    for team_id in (team1_id, team2_id):
        team_matches = db.scalars(
            select(Match)
            .where(
                ((Match.team1_id == team_id) | (Match.team2_id == team_id))
                & (Match.winner_id.is_not(None))
            )
            .order_by(Match.match_date.desc(), Match.id.desc())
        ).all()
        team_wins = sum(1 for match in team_matches if match.winner_id == team_id)
        wins[team_id] = round(team_wins * 100.0 / max(1, len(team_matches)), 1)
        recent5 = ["W" if m.winner_id == team_id else "L" for m in team_matches[:5]]
        team_totals[team_id] = {"played": len(team_matches), "won": team_wins, "recent_form": list(reversed(recent5))}

    if h2h_total:
        team1_probability = round(h2h_wins[team1_id] * 100.0 / h2h_total, 1)
    else:
        team1_probability = round(
            50.0 + (wins[team1_id] - wins[team2_id]) * 0.25,
            1,
        )
    team1_probability = max(5.0, min(95.0, team1_probability))

    if h2h_total >= 10:
        confidence = "Moderate (10+ head-to-head matches)"
    elif h2h_total >= 3:
        confidence = "Low-Moderate (small head-to-head sample)"
    else:
        confidence = "Low (very limited historical overlap)"

    factors = [
        {
            "label": "Head-to-head wins",
            "team1_value": h2h_wins[team1_id],
            "team2_value": h2h_wins[team2_id],
            "detail": f"{h2h_total} historical head-to-head matches with recorded result",
        },
        {
            "label": "Overall win rate",
            "team1_value": f"{wins[team1_id]}%",
            "team2_value": f"{wins[team2_id]}%",
            "detail": f"{team_totals[team1_id]['played']} vs {team_totals[team2_id]['played']} matches played",
        },
    ]
    if venue and venue_h2h_total > 0:
        factors.append(
            {
                "label": f"At {venue}",
                "team1_value": venue_h2h_wins[team1_id],
                "team2_value": venue_h2h_wins[team2_id],
                "detail": f"{venue_h2h_total} head-to-head matches at matching venue",
            }
        )

    return {
        "badge": "AI PREDICTION",
        "team1": teams[team1_id],
        "team2": teams[team2_id],
        "team1_win_probability": team1_probability,
        "team2_win_probability": round(100.0 - team1_probability, 1),
        "historical_matches": h2h_total,
        "h2h_wins": {teams[team1_id]: h2h_wins[team1_id], teams[team2_id]: h2h_wins[team2_id]},
        "team_win_rates": {
            teams[team1_id]: wins[team1_id],
            teams[team2_id]: wins[team2_id],
        },
        "team_stats": {
            teams[team1_id]: team_totals[team1_id],
            teams[team2_id]: team_totals[team2_id],
        },
        "factors": factors,
        "confidence": confidence,
        "venue": venue or "Not specified",
        "match_type": match_type or "Not specified",
        "model": "Logistic-free baseline using overall win rate and head-to-head wins",
        "accuracy": None,
        "key_players": [],
        "caveat": "AI estimate from imported historical records; sample size and unavailable features limit confidence.",
    }


@router.get("/overview")
def platform_overview(db: Session = Depends(get_db)):
    def compute():
        counts = {
            "matches": int(db.scalar(select(func.count()).select_from(Match)) or 0),
            "players": int(db.scalar(select(func.count()).select_from(Player)) or 0),
            "teams": int(db.scalar(select(func.count()).select_from(Team)) or 0),
            "tournaments": int(db.scalar(select(func.count()).select_from(Tournament)) or 0),
            "deliveries": int(db.scalar(select(func.count()).select_from(Delivery)) or 0),
            "videos": int(db.scalar(select(func.count()).select_from(Video)) or 0),
            "completed_videos": int(
                db.scalar(select(func.count()).select_from(Video).where(Video.status == "ready"))
                or db.scalar(select(func.count()).select_from(Video).where(Video.status == "completed"))
                or 0
            ),
        }
        year_col = extract("year", Match.match_date)
        season_rows = db.execute(
            select(year_col, func.count(Match.id))
            .where(Match.match_date.is_not(None))
            .group_by(year_col)
            .order_by(year_col)
        ).all()
        season_run_map = {}
        for yr, runs, balls in db.execute(
            select(extract("year", Match.match_date), func.sum(Delivery.runs_total), func.sum(X.legal_n))
            .join(Match, Match.id == Delivery.match_id)
            .where(Match.match_date.is_not(None))
            .group_by(extract("year", Match.match_date))
        ).all():
            if yr is not None:
                season_run_map[int(yr)] = (int(runs or 0), int(balls or 0))

        season_trend = []
        for yr, m_count in season_rows:
            if yr is None:
                continue
            y_int = int(yr)
            r_sum, b_sum = season_run_map.get(y_int, (0, 0))
            season_trend.append(
                {
                    "season": y_int,
                    "matches": int(m_count or 0),
                    "runs": r_sum,
                    "run_rate": round(r_sum * 6.0 / b_sum, 2) if b_sum else 0.0,
                }
            )

        phase_rows = db.execute(
            select(
                Delivery.phase,
                func.sum(Delivery.runs_total),
                func.sum(X.legal_n),
                func.sum(X.bowler_wicket),
                func.sum(X.legal_boundary),
            )
            .where(Delivery.phase.in_(("powerplay", "middle", "death")))
            .group_by(Delivery.phase)
        ).all()
        phase_averages = {}
        for ph, r_sum, b_sum, w_sum, bd_sum in phase_rows:
            balls = int(b_sum or 0)
            phase_averages[ph] = {
                "phase": ph,
                "runs": int(r_sum or 0),
                "balls": balls,
                "wickets": int(w_sum or 0),
                "run_rate": round(int(r_sum or 0) * 6.0 / balls, 2) if balls else 0.0,
                "boundary_pct": round(int(bd_sum or 0) * 100.0 / balls, 1) if balls else 0.0,
            }

        tournaments = [
            {"name": name, "matches": int(cnt or 0)}
            for name, cnt in db.execute(
                select(Tournament.name, func.count(Match.id))
                .join(Match, Match.tournament_id == Tournament.id)
                .group_by(Tournament.id, Tournament.name)
                .order_by(func.count(Match.id).desc())
                .limit(6)
            ).all()
        ]
        return {
            "counts": counts,
            "season_trend": season_trend,
            "phase_averages": [phase_averages[p] for p in ("powerplay", "middle", "death") if p in phase_averages],
            "tournaments": tournaments,
        }

    data = cache.get_or_compute(("platform_overview",), compute, ttl=300)
    videos = db.scalars(select(Video).order_by(Video.created_at.desc()).limit(4)).all()
    recent_videos = [
        {
            "id": v.id,
            "filename": v.filename,
            "status": "completed" if v.status == "ready" else v.status,
            "tracking_status": v.tracking_status,
            "duration_s": v.duration_s,
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }
        for v in videos
    ]
    return {**data, "recent_videos": recent_videos}
