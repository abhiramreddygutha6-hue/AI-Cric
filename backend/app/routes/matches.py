from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, extract, func, or_, select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import Delivery, Match, Player, Team, Tournament
from app.schemas import InningsSummary, MatchDetail, MatchOut
from app.services.stats import BOWLER_WICKET_KINDS

router = APIRouter(tags=["matches"])


def _names(db, model):
    return {r.id: r.name for r in db.scalars(select(model))}


def _to_out(m, teams, tournaments):
    return {
        "id": m.id, "source_id": m.source_id,
        "tournament": tournaments.get(m.tournament_id),
        "team1": teams[m.team1_id], "team2": teams[m.team2_id],
        "venue": m.venue, "match_date": m.match_date, "match_type": m.match_type,
        "winner": teams.get(m.winner_id),
    }


@router.get("/matches/filters")
def match_filters(db: Session = Depends(get_db)):
    tournaments = db.scalars(select(Tournament.name).order_by(Tournament.name)).all()
    formats = [
        f for f in db.scalars(select(Match.match_type).where(Match.match_type.is_not(None)).distinct()).all() if f
    ]
    seasons = sorted(
        {
            int(y)
            for y in db.scalars(
                select(extract("year", Match.match_date)).where(Match.match_date.is_not(None)).distinct()
            ).all()
            if y is not None
        },
        reverse=True,
    )
    venues = [
        v for v in db.scalars(select(Match.venue).where(Match.venue.is_not(None)).distinct().order_by(Match.venue)).all() if v
    ]
    return {"tournaments": tournaments, "formats": sorted(formats), "seasons": seasons, "venues": venues}


@router.get("/matches", response_model=list[MatchOut])
def list_matches(team: str | None = None, tournament: str | None = None,
                 match_type: str | None = None, season: int | None = None,
                 limit: int = Query(50, le=200), offset: int = 0, db: Session = Depends(get_db)):
    stmt = select(Match).order_by(Match.match_date.desc(), Match.id.desc())
    if team:
        ids = db.scalars(select(Team.id).where(Team.name.ilike(f"%{team}%"))).all()
        stmt = stmt.where(or_(Match.team1_id.in_(ids), Match.team2_id.in_(ids)))
    if tournament:
        tids = db.scalars(select(Tournament.id).where(Tournament.name.ilike(f"%{tournament}%"))).all()
        stmt = stmt.where(Match.tournament_id.in_(tids))
    if match_type:
        stmt = stmt.where(Match.match_type.ilike(match_type))
    if season:
        stmt = stmt.where(extract("year", Match.match_date) == season)
    matches = db.scalars(stmt.limit(limit).offset(offset)).all()
    teams, tournaments = _names(db, Team), _names(db, Tournament)
    return [_to_out(m, teams, tournaments) for m in matches]


@router.get("/matches/{match_id}", response_model=MatchDetail)
def get_match(match_id: int, db: Session = Depends(get_db)):
    m = db.get(Match, match_id)
    if not m:
        raise HTTPException(404, "match not found")
    teams, tournaments = _names(db, Team), _names(db, Tournament)

    legal = case((Delivery.extra_type.in_(("wides", "noballs")), 0), else_=1)
    wicket = case((Delivery.is_wicket.is_(True), 1), else_=0)
    rows = db.execute(
        select(Delivery.innings, Delivery.batting_team_id,
               func.sum(Delivery.runs_total), func.sum(wicket), func.sum(legal))
        .where(Delivery.match_id == match_id)
        .group_by(Delivery.innings, Delivery.batting_team_id)
        .order_by(Delivery.innings)
    ).all()
    innings = [InningsSummary(innings=r[0], batting_team=teams.get(r[1]),
                              runs=int(r[2] or 0), wickets=int(r[3] or 0), legal_balls=int(r[4] or 0))
               for r in rows]
    total = db.scalar(select(func.count()).select_from(Delivery).where(Delivery.match_id == match_id))
    return MatchDetail(**_to_out(m, teams, tournaments), deliveries_count=total or 0, innings=innings)


def _phase_bucket(over_no: int, phase: str | None) -> str:
    if phase in ("powerplay", "middle", "death"):
        return phase
    if over_no < 6:
        return "powerplay"
    if over_no < 15:
        return "middle"
    return "death"


@router.get("/matches/{match_id}/analytics")
def match_analytics(match_id: int, db: Session = Depends(get_db)):
    m = db.get(Match, match_id)
    if not m:
        raise HTTPException(404, "match not found")
    teams = _names(db, Team)
    players = _names(db, Player)
    rows = db.execute(
        select(
            Delivery.innings,
            Delivery.batting_team_id,
            Delivery.over_no,
            Delivery.ball_no,
            Delivery.phase,
            Delivery.batter_id,
            Delivery.bowler_id,
            Delivery.runs_batter,
            Delivery.runs_extras,
            Delivery.runs_total,
            Delivery.extra_type,
            Delivery.is_wicket,
            Delivery.wicket_kind,
        )
        .where(Delivery.match_id == match_id)
        .order_by(Delivery.innings, Delivery.over_no, Delivery.ball_no, Delivery.id)
    ).all()

    by_inn: dict[int, list] = {}
    for row in rows:
        by_inn.setdefault(row.innings, []).append(row)

    innings_out = []
    for inn in sorted(by_inn):
        rs = by_inn[inn]
        phases = {
            "powerplay": {"runs": 0, "wickets": 0, "balls": 0, "dots": 0, "fours": 0, "sixes": 0},
            "middle": {"runs": 0, "wickets": 0, "balls": 0, "dots": 0, "fours": 0, "sixes": 0},
            "death": {"runs": 0, "wickets": 0, "balls": 0, "dots": 0, "fours": 0, "sixes": 0},
        }
        dist = {"dots": 0, "ones": 0, "twos": 0, "threes": 0, "fours": 0, "sixes": 0, "extras": 0}
        overs: dict[int, dict] = {}
        matchups: dict[tuple[int, int], dict] = {}

        for r in rs:
            is_legal = r.extra_type not in ("wides", "noballs")
            is_faced = r.extra_type != "wides"
            ph = phases[_phase_bucket(r.over_no, r.phase)]
            ph["runs"] += r.runs_total
            if is_legal:
                ph["balls"] += 1
            if r.is_wicket and r.wicket_kind not in ("retired hurt", "retired not out"):
                ph["wickets"] += 1
            if is_legal and r.runs_total == 0:
                ph["dots"] += 1
            if r.runs_batter == 4:
                ph["fours"] += 1
            elif r.runs_batter == 6:
                ph["sixes"] += 1

            if r.runs_extras > 0:
                dist["extras"] += 1
            if is_faced:
                rb = r.runs_batter
                if rb == 0 and r.runs_extras == 0:
                    dist["dots"] += 1
                elif rb == 1:
                    dist["ones"] += 1
                elif rb == 2:
                    dist["twos"] += 1
                elif rb == 3:
                    dist["threes"] += 1
                elif rb == 4:
                    dist["fours"] += 1
                elif rb >= 6:
                    dist["sixes"] += 1

            ov = overs.setdefault(r.over_no + 1, {"over": r.over_no + 1, "runs": 0, "wickets": 0, "balls": 0})
            ov["runs"] += r.runs_total
            if is_legal:
                ov["balls"] += 1
            if r.is_wicket and r.wicket_kind not in ("retired hurt", "retired not out"):
                ov["wickets"] += 1

            key = (r.batter_id, r.bowler_id)
            cell = matchups.setdefault(
                key,
                {
                    "batter_id": r.batter_id,
                    "batter": players.get(r.batter_id, "?"),
                    "bowler_id": r.bowler_id,
                    "bowler": players.get(r.bowler_id, "?"),
                    "runs": 0,
                    "balls": 0,
                    "fours": 0,
                    "sixes": 0,
                    "dots": 0,
                    "dismissals": 0,
                },
            )
            cell["runs"] += r.runs_batter
            if is_faced:
                cell["balls"] += 1
                if r.runs_batter == 4:
                    cell["fours"] += 1
                elif r.runs_batter == 6:
                    cell["sixes"] += 1
                if r.runs_batter == 0 and r.runs_extras == 0:
                    cell["dots"] += 1
            if r.is_wicket and r.wicket_kind in BOWLER_WICKET_KINDS:
                cell["dismissals"] += 1

        phase_list = []
        for name in ("powerplay", "middle", "death"):
            item = phases[name]
            phase_list.append(
                {
                    "phase": name,
                    **item,
                    "overs": f"{item['balls'] // 6}.{item['balls'] % 6}",
                    "run_rate": round(item["runs"] * 6 / item["balls"], 2) if item["balls"] else 0.0,
                }
            )

        cum_runs = 0
        cum_balls = 0
        run_rate_series = []
        for ov_num in sorted(overs):
            ov = overs[ov_num]
            cum_runs += ov["runs"]
            cum_balls += ov["balls"]
            run_rate_series.append(
                {
                    "over": ov_num,
                    "runs": ov["runs"],
                    "wickets": ov["wickets"],
                    "cumulative": cum_runs,
                    "over_run_rate": round(ov["runs"] * 6 / max(1, ov["balls"]), 2),
                    "cumulative_run_rate": round(cum_runs * 6 / max(1, cum_balls), 2),
                }
            )

        bvb = sorted(
            [
                {
                    **c,
                    "strike_rate": round(c["runs"] * 100 / c["balls"], 1) if c["balls"] else 0.0,
                }
                for c in matchups.values()
                if c["balls"] > 0
            ],
            key=lambda x: (x["runs"], x["balls"]),
            reverse=True,
        )

        innings_out.append(
            {
                "innings": inn,
                "batting_team": teams.get(rs[0].batting_team_id),
                "total_runs": cum_runs,
                "run_rate": round(cum_runs * 6 / max(1, cum_balls), 2),
                "phases": phase_list,
                "run_distribution": dist,
                "run_rate_progression": run_rate_series,
                "batter_vs_bowler": bvb,
            }
        )

    return {"match_id": match_id, "innings": innings_out}
