from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import FranchiseSeasonSquad, Team
from app.services.ipl_squads import (
    PARTICIPATION_COLUMNS,
    ROSTER_COLUMNS,
    import_squads,
    list_squads,
    parse_csv,
    squad_coverage,
)

router = APIRouter(tags=["IPL squads"])


async def _read_csv(file: UploadFile, columns: set[str], label: str) -> list[dict[str, str]]:
    try:
        text = (await file.read()).decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(400, f"{label} must be a UTF-8 CSV") from exc
    try:
        return parse_csv(text, columns, label)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/import/ipl-squads")
async def import_ipl_squads(
    squad_file: UploadFile | None = File(None),
    participation_file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    if squad_file is None and participation_file is None:
        raise HTTPException(400, "provide a squad CSV, a participation CSV, or both")
    squads = await _read_csv(squad_file, ROSTER_COLUMNS, "squad") if squad_file else None
    participations = (
        await _read_csv(participation_file, PARTICIPATION_COLUMNS, "participation")
        if participation_file else None
    )
    try:
        result = import_squads(db, squads, participations)
        db.commit()
    except ValueError as exc:
        db.rollback()
        raise HTTPException(400, str(exc)) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "squad import conflicts with existing records; no rows were committed") from exc
    return result


@router.get("/squads")
def get_squads(
    season: int | None = Query(None, ge=2008, le=2026),
    franchise_name: str | None = None,
    played_only: bool = False,
    limit: int = Query(500, ge=1, le=2000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    try:
        return list_squads(
            db, season=season, franchise_name=franchise_name, played_only=played_only,
            limit=limit, offset=offset,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/squads/options")
def squad_options(db: Session = Depends(get_db)):
    seasons = db.scalars(select(FranchiseSeasonSquad.season).distinct().order_by(
        FranchiseSeasonSquad.season.desc()
    )).all()
    franchises = db.scalars(select(Team.name).join(
        FranchiseSeasonSquad, FranchiseSeasonSquad.franchise_id == Team.id
    ).distinct().order_by(Team.name)).all()
    return {"seasons": seasons, "franchises": franchises}


@router.get("/squads/coverage")
def get_squad_coverage(db: Session = Depends(get_db)):
    return squad_coverage(db)
