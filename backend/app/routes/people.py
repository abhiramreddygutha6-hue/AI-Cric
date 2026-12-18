from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import case, extract, func, or_, select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Delivery, Match, MatchPlayer, Player, SeasonSquad, Team
from app.routes.roles import _roles
from app.services import sql_exprs as X
from app.services.squad_view import build_squad, merge_auction_squad, team_history

router = APIRouter(tags=["people"])


def _years(db, *where):
    return dict(db.execute(select(Match.id, extract("year", Match.match_date)).where(*where)).all())


@router.get("/seasons")
def seasons(db: Session = Depends(get_db)):
    year = extract("year", Match.match_date)
    rows = db.execute(select(year, func.count(Match.id)).where(Match.match_date.is_not(None)).group_by(year).order_by(year)).all()
    return {"seasons": [{"year": int(y), "matches": n} for y, n in rows], "matches": sum(n for _, n in rows)}


@router.get("/directory/players")
def photo_directory(db: Session = Depends(get_db)):
    rows = db.execute(select(Player.name, Player.photo_url, Player.photo_credit).where(Player.photo_url.is_not(None))).all()
    return {"photos": {n: {"url": u, "credit": c} for n, u, c in rows}}


@router.get("/teams/{team_id}/squad")
def team_squad(team_id: int, season: int | None = None, db: Session = Depends(get_db)):
    team = db.get(Team, team_id)
    if not team:
        raise HTTPException(404, "team not found")
    cond = [or_(Match.team1_id == team_id, Match.team2_id == team_id)]
    if season:
        cond.append(extract("year", Match.match_date) == season)
    mids = select(Match.id).where(*cond)

    lineup = {(r[0], r[1]) for r in db.execute(select(MatchPlayer.player_id, MatchPlayer.match_id).where(
        MatchPlayer.team_id == team_id, MatchPlayer.match_id.in_(mids)))}
    batted = {(r[0], r[1]) for r in db.execute(select(Delivery.batter_id, Delivery.match_id).where(
        Delivery.batting_team_id == team_id, Delivery.match_id.in_(mids)).distinct())}
    bowled = {(r[0], r[1]) for r in db.execute(select(Delivery.bowler_id, Delivery.match_id).where(
        Delivery.batting_team_id != team_id, Delivery.match_id.in_(mids)).distinct())}
    runs = dict(db.execute(select(Delivery.batter_id, func.sum(Delivery.runs_batter)).where(
        Delivery.batting_team_id == team_id, Delivery.match_id.in_(mids)).group_by(Delivery.batter_id)).all())
    wickets = dict(db.execute(select(Delivery.bowler_id, func.sum(X.bowler_wicket)).where(
        Delivery.batting_team_id != team_id, Delivery.match_id.in_(mids)).group_by(Delivery.bowler_id)).all())
    names = dict(db.execute(select(Player.id, Player.name)).all())
    overseas = dict(db.execute(select(Player.id, Player.is_overseas)).all())
    roles = _roles(db)
    played = build_squad(lineup | batted | bowled, _years(db, *cond), names, runs, wickets, roles)
    squad_seasons = sorted(r[0] for r in db.execute(select(SeasonSquad.season).where(SeasonSquad.team_id == team_id).distinct()))
    auction = []
    if season:
        auction = [tuple(r) for r in db.execute(select(
            SeasonSquad.player_id, SeasonSquad.is_overseas, SeasonSquad.captain, SeasonSquad.price_cr, SeasonSquad.acquired
        ).where(SeasonSquad.team_id == team_id, SeasonSquad.season == season))]
    if auction:
        players, source = merge_auction_squad(played, auction, names, roles, overseas), "squad"
    else:
        players = [{**p, "in_squad": None, "overseas": overseas.get(p["player_id"]), "captain": False, "price_cr": None,
                    "acquired": None} for p in played]
        source = "played"
    return {"team": {"id": team.id, "name": team.name}, "season": season, "uses_lineups": bool(lineup),
            "source": source, "squad_seasons": squad_seasons, "players": players}


@router.get("/players/{player_id}/teams")
def player_teams(player_id: int, db: Session = Depends(get_db)):
    if not db.get(Player, player_id):
        raise HTTPException(404, "player not found")
    pairs = {(r[0], r[1]) for r in db.execute(select(MatchPlayer.team_id, MatchPlayer.match_id).where(MatchPlayer.player_id == player_id))}
    pairs |= {(r[0], r[1]) for r in db.execute(select(Delivery.batting_team_id, Delivery.match_id).where(
        Delivery.batter_id == player_id).distinct())}
    fielding_team = case((Delivery.batting_team_id == Match.team1_id, Match.team2_id), else_=Match.team1_id)
    pairs |= {(r[0], r[1]) for r in db.execute(select(fielding_team, Delivery.match_id).select_from(Delivery).join(
        Match, Match.id == Delivery.match_id).where(Delivery.bowler_id == player_id).distinct())}
    team_names = dict(db.execute(select(Team.id, Team.name)).all())
    return {"teams": team_history(pairs, _years(db), team_names)}
