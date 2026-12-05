import json
import os
import time
import urllib.parse
import urllib.request
from collections import deque
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Delivery, Match, Player, Team, WaitlistEntry

router = APIRouter(tags=["premium"])
_live_cache: dict[str, object] = {"expires": 0.0, "payload": None}
_waitlist_requests: dict[str, deque[float]] = {}


class WaitlistIn(BaseModel):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _cache_live_payload(payload: dict) -> dict:
    ttl = max(20, min(60, int(os.getenv("CRICKET_LIVE_CACHE_SECONDS", "45"))))
    _live_cache["expires"] = time.monotonic() + ttl
    _live_cache["payload"] = payload
    return payload


def _normalize_cricketdata(payload: dict) -> list[dict]:
    matches = payload.get("data") or payload.get("matches") or []
    normalized = []
    for match in matches:
        if not isinstance(match, dict):
            continue
        teams = match.get("teams") or match.get("teamInfo") or []
        team_names = [
            team.get("name") or team.get("teamName")
            for team in teams
            if isinstance(team, dict)
        ]
        scores = match.get("score") or []
        score_rows = []
        if isinstance(scores, list):
            for score in scores:
                if isinstance(score, dict):
                    score_rows.append(
                        {
                            "team": score.get("inning") or score.get("team"),
                            "runs": score.get("r"),
                            "wickets": score.get("w"),
                            "overs": score.get("o"),
                        }
                    )
        normalized.append(
            {
                "id": str(match.get("id") or match.get("matchId") or ""),
                "name": match.get("name") or match.get("matchName"),
                "status": match.get("status") or match.get("matchStatus"),
                "teams": team_names,
                "scores": score_rows,
                "matchType": match.get("matchType"),
                "venue": match.get("venue"),
                "date": match.get("date"),
            }
        )
    return normalized


@router.get("/live")
def live_matches():
    cached = _live_cache["payload"]
    if cached is not None and time.monotonic() < float(_live_cache["expires"]):
        return cached

    api_key = os.getenv("CRICKET_API_KEY", "").strip()
    if not api_key:
        return _cache_live_payload(
            {
                "configured": False,
                "matches": [],
                "message": "Live data not configured.",
                "source": "CricketData.org",
            }
        )

    url = "https://api.cricapi.com/v1/currentMatches?" + urllib.parse.urlencode(
        {"apikey": api_key, "offset": 0}
    )
    try:
        with urllib.request.urlopen(url, timeout=8) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        return _cache_live_payload(
            {
                "configured": True,
                "matches": [],
                "message": f"Live feed unavailable: {type(exc).__name__}",
                "source": "CricketData.org",
            }
        )

    matches = _normalize_cricketdata(payload)
    if not matches:
        message = "No live matches right now."
    else:
        message = None
    return _cache_live_payload(
        {
            "configured": True,
            "matches": matches,
            "message": message,
            "source": "CricketData.org",
        }
    )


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
    wicket_rows = db.execute(
        select(Delivery.bowler_id, func.sum(Delivery.is_wicket))
        .where(Delivery.is_wicket.is_(True))
        .group_by(Delivery.bowler_id)
        .order_by(func.sum(Delivery.is_wicket).desc())
        .limit(limit)
    ).all()
    names = dict(db.execute(select(Player.id, Player.name)).all())
    return {
        "top_run_scorers": [
            {"player_id": player_id, "name": names.get(player_id, "?"), "runs": int(runs or 0)}
            for player_id, runs in run_rows
        ],
        "top_wicket_takers": [
            {"player_id": player_id, "name": names.get(player_id, "?"), "wickets": int(wickets or 0)}
            for player_id, wickets in wicket_rows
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
    bowler_rows = db.execute(
        select(Delivery.bowler_id, func.sum(Delivery.is_wicket), func.count(Delivery.id))
        .group_by(Delivery.bowler_id)
        .having(func.count(Delivery.id) >= 10)
        .order_by((func.sum(Delivery.is_wicket) * 100.0 / func.count(Delivery.id)).desc())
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
    h2h_total = 0
    h2h_wins = {team1_id: 0, team2_id: 0}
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

    for team_id in (team1_id, team2_id):
        team_matches = db.scalars(
            select(Match).where(
                ((Match.team1_id == team_id) | (Match.team2_id == team_id))
                & (Match.winner_id.is_not(None))
            )
        ).all()
        team_wins = sum(1 for match in team_matches if match.winner_id == team_id)
        wins[team_id] = round(team_wins * 100.0 / max(1, len(team_matches)), 1)

    if h2h_total:
        team1_probability = round(h2h_wins[team1_id] * 100.0 / h2h_total, 1)
    else:
        team1_probability = 50.0
        team1_probability = round(
            50.0 + (wins[team1_id] - wins[team2_id]) * 0.25,
            1,
        )
    team1_probability = max(5.0, min(95.0, team1_probability))

    return {
        "badge": "AI PREDICTION",
        "team1": teams[team1_id],
        "team2": teams[team2_id],
        "team1_win_probability": team1_probability,
        "team2_win_probability": round(100.0 - team1_probability, 1),
        "historical_matches": h2h_total,
        "team_win_rates": {
            teams[team1_id]: wins[team1_id],
            teams[team2_id]: wins[team2_id],
        },
        "venue": venue or "Not specified",
        "match_type": match_type or "Not specified",
        "model": "Logistic-free baseline using overall win rate and head-to-head wins",
        "accuracy": None,
        "key_players": [],
        "caveat": "AI estimate from imported historical records; sample size and unavailable features limit confidence.",
    }
