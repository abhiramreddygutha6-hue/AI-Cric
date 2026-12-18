"""Validation and persistence for source-backed IPL squad and participation CSVs."""
import csv
import io
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import FranchiseSeasonSquad, MatchParticipation, Player, PlayerNameAlias, Team
from app.services.franchises import CANONICAL, CURRENT_IPL, FORMER_IPL, canonical_team

ROSTER_COLUMN_ORDER = (
    "franchise_name", "franchise_code", "season", "player_name", "role", "acquisition_type",
    "price_inr", "played_in_season", "photo_source_type", "jersey_photo_url",
    "jersey_primary_hex", "jersey_secondary_hex", "roster_verification_status",
)
ROSTER_COLUMNS = set(ROSTER_COLUMN_ORDER)
PARTICIPATION_COLUMNS = {"match_id", "season", "franchise_name", "player_name", "played_flag"}
ACQUISITION_TYPES = {"Auction", "Retained", "Traded", "Replacement"}
PHOTO_TYPES = {
    "verified_season_jersey", "verified_franchise_era_jersey", "fallback_jersey_avatar",
}
ROSTER_STATUSES = {"verified", "partially_verified", "unverified"}
FRANCHISE_SEASONS = {
    "Chennai Super Kings": set(range(2008, 2016)) | set(range(2018, 2027)),
    "Delhi Capitals": set(range(2008, 2027)),
    "Punjab Kings": set(range(2008, 2027)),
    "Kolkata Knight Riders": set(range(2008, 2027)),
    "Mumbai Indians": set(range(2008, 2027)),
    "Rajasthan Royals": set(range(2008, 2016)) | set(range(2018, 2027)),
    "Royal Challengers Bengaluru": set(range(2008, 2027)),
    "Deccan Chargers": set(range(2008, 2013)),
    "Sunrisers Hyderabad": set(range(2013, 2027)),
    "Pune Warriors India": set(range(2011, 2014)),
    "Kochi Tuskers Kerala": {2011},
    "Gujarat Lions": {2016, 2017},
    "Rising Pune Supergiant": {2016, 2017},
    "Gujarat Titans": set(range(2022, 2027)),
    "Lucknow Super Giants": set(range(2022, 2027)),
}
KNOWN_FRANCHISES = set(CURRENT_IPL) | set(FORMER_IPL) | set(CANONICAL)
FRANCHISE_CODES = {
    "Chennai Super Kings": "CSK",
    "Delhi Capitals": "DC",
    "Punjab Kings": "PBKS",
    "Kolkata Knight Riders": "KKR",
    "Mumbai Indians": "MI",
    "Rajasthan Royals": "RR",
    "Royal Challengers Bengaluru": "RCB",
    "Deccan Chargers": "DCH",
    "Sunrisers Hyderabad": "SRH",
    "Pune Warriors India": "PWI",
    "Kochi Tuskers Kerala": "KTK",
    "Gujarat Lions": "GL",
    "Rising Pune Supergiant": "RPS",
    "Gujarat Titans": "GT",
    "Lucknow Super Giants": "LSG",
}
FRANCHISE_PALETTES = {
    "CSK": ("#F9CD05", "#0B4EA2"),
    "DC": ("#17449B", "#EF1B23"),
    "PBKS": ("#D71920", "#C0C0C0"),
    "KKR": ("#3A225D", "#D4AF37"),
    "MI": ("#004BA0", "#D1AB3E"),
    "RR": ("#EA1A85", "#254AA5"),
    "RCB": ("#C8102E", "#E8B923"),
    "DCH": ("#1F3A93", "#D9A441"),
    "SRH": ("#F26522", "#1B1B1B"),
    "PWI": ("#2BB5E8", "#1B1B1B"),
    "KTK": ("#F58220", "#5B2A86"),
    "GL": ("#F26B21", "#1B1B1B"),
    "RPS": ("#6C2F8F", "#E7A33B"),
    "GT": ("#1C2E4A", "#B08D57"),
    "LSG": ("#1BA1E2", "#F57C00"),
}


def franchise_code_for(franchise: str, season: int) -> str:
    if franchise == "Delhi Capitals" and season <= 2018:
        return "DD"
    if franchise == "Punjab Kings" and season <= 2020:
        return "KXIP"
    return FRANCHISE_CODES[franchise]


def franchise_palette(franchise: str) -> tuple[str, str]:
    return FRANCHISE_PALETTES[FRANCHISE_CODES[franchise]]


def normalize_player_name(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name).casefold()
    return " ".join("".join(
        character if character.isalnum() else " "
        for character in normalized
        if not unicodedata.combining(character)
    ).split())


@lru_cache(maxsize=1)
def _player_name_aliases() -> dict[str, str]:
    path = Path(__file__).resolve().parents[3] / "data" / "player_names.csv"
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8-sig") as file:
        aliases = {}
        for row in csv.DictReader(file):
            key, full_name = row.get("key", "").strip(), row.get("full_name", "").strip()
            if not key or not full_name:
                continue
            normalized = normalize_player_name(key)
            if normalized in aliases and aliases[normalized] != full_name:
                raise ValueError(f"player alias {key!r} maps to multiple canonical names")
            aliases[normalized] = full_name
    return aliases


def parse_csv(text: str, required_columns: set[str], label: str) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError(f"{label} CSV is missing its header row")
    if len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise ValueError(f"{label} CSV has duplicate column names")
    missing = required_columns - set(reader.fieldnames)
    extra = set(reader.fieldnames) - required_columns
    if missing:
        raise ValueError(f"{label} CSV is missing columns: {', '.join(sorted(missing))}")
    if extra:
        raise ValueError(f"{label} CSV has unexpected columns: {', '.join(sorted(extra))}")
    rows = []
    for row_number, row in enumerate(reader, start=2):
        if not any((value or "").strip() for value in row.values()):
            continue
        if None in row:
            raise ValueError(f"{label} CSV row {row_number} has more values than the header")
        rows.append({key: (value or "").strip() for key, value in row.items()})
    if not rows:
        raise ValueError(f"{label} CSV contains no data rows")
    return rows


def _http_url(value: str, field: str, *, https_only: bool = False) -> str:
    if any(character.isspace() for character in value):
        raise ValueError(f"{field} must be a valid URL without whitespace")
    try:
        parsed = urlparse(value)
    except ValueError as exc:
        raise ValueError(f"{field} must be a valid URL") from exc
    allowed = {"https"} if https_only else {"http", "https"}
    if parsed.scheme not in allowed or not parsed.hostname:
        schemes = "HTTPS" if https_only else "HTTP or HTTPS"
        raise ValueError(f"{field} must be an absolute {schemes} URL")
    return value


def _season(value: str, franchise: str) -> int:
    try:
        season = int(value)
    except ValueError as exc:
        raise ValueError(f"invalid season for {franchise}: {value!r}") from exc
    if season not in FRANCHISE_SEASONS.get(franchise, set()):
        raise ValueError(f"{franchise} did not have an IPL squad in season {season}")
    return season


def _franchise(value: str) -> str:
    franchise = canonical_team(value)
    if franchise not in KNOWN_FRANCHISES or franchise not in FRANCHISE_SEASONS:
        raise ValueError(f"unknown IPL franchise: {value!r}")
    return franchise


def _bool(value: str, field: str) -> bool:
    normalized = value.casefold()
    if normalized in {"true", "1", "yes"}:
        return True
    if normalized in {"false", "0", "no"}:
        return False
    raise ValueError(f"{field} must be true or false")


def _hex_color(value: str, fallback: str, field: str) -> str:
    if not value:
        return fallback
    if not re.fullmatch(r"#[0-9A-Fa-f]{6}", value):
        raise ValueError(f"{field} must be a #RRGGBB color")
    return value.upper()


def _roster_rows(rows: list[dict[str, str]]) -> list[dict]:
    result = []
    seen = set()
    for row_number, row in enumerate(rows, start=2):
        franchise = _franchise(row["franchise_name"])
        season = _season(row["season"], franchise)
        name, role = row["player_name"].strip(), row["role"].strip()
        if not name or not role:
            raise ValueError(f"squad row {row_number}: player_name and role are required")
        code = franchise_code_for(franchise, season)
        provided_code = row["franchise_code"].strip().upper()
        if provided_code and provided_code != code:
            raise ValueError(
                f"squad row {row_number}: franchise_code {provided_code!r} does not match "
                f"{franchise} in {season} (expected {code})"
            )
        acquisition = row["acquisition_type"].strip().title()
        if acquisition not in ACQUISITION_TYPES:
            raise ValueError(f"squad row {row_number}: invalid acquisition_type")
        price = None
        if row["price_inr"]:
            try:
                price = Decimal(row["price_inr"])
            except InvalidOperation as exc:
                raise ValueError(f"squad row {row_number}: price_inr must be a non-negative number") from exc
            if not price.is_finite() or price < 0 or price >= Decimal("1000000000000"):
                raise ValueError(f"squad row {row_number}: price_inr must be a non-negative number below 1 trillion")
        source_type = row["photo_source_type"].strip()
        if source_type not in PHOTO_TYPES:
            raise ValueError(f"squad row {row_number}: invalid photo_source_type")
        photo_url = row["jersey_photo_url"]
        if source_type in {"verified_season_jersey", "verified_franchise_era_jersey"}:
            if not photo_url:
                raise ValueError(f"squad row {row_number}: verified jersey photos need an image URL")
            _http_url(photo_url, "jersey_photo_url", https_only=True)
        elif photo_url:
            raise ValueError(f"squad row {row_number}: fallback jersey avatars must not include a photo URL")
        verification_status = row["roster_verification_status"].strip().casefold()
        if verification_status not in ROSTER_STATUSES:
            raise ValueError(f"squad row {row_number}: invalid roster_verification_status")
        default_primary, default_secondary = franchise_palette(franchise)
        primary = _hex_color(row["jersey_primary_hex"], default_primary, "jersey_primary_hex")
        secondary = _hex_color(row["jersey_secondary_hex"], default_secondary, "jersey_secondary_hex")
        played = _bool(row["played_in_season"], "played_in_season")
        key = (franchise, season, normalize_player_name(name))
        if key in seen:
            raise ValueError(f"squad row {row_number}: duplicate player/franchise/season")
        seen.add(key)
        result.append({
            "franchise": franchise, "franchise_code": code, "season": season, "name": name, "role": role,
            "acquisition": acquisition, "price": price,
            "played": played, "photo_url": photo_url or None, "photo_type": source_type,
            "primary": primary, "secondary": secondary, "verification_status": verification_status,
        })
    return result


def _participation_rows(rows: list[dict[str, str]]) -> list[dict]:
    result = []
    seen = set()
    for row_number, row in enumerate(rows, start=2):
        franchise = _franchise(row["franchise_name"])
        season = _season(row["season"], franchise)
        match_id, player_name = row["match_id"], row["player_name"]
        if not match_id or not player_name:
            raise ValueError(f"participation row {row_number}: match_id and player_name are required")
        played = _bool(row["played_flag"], "played_flag")
        key = (match_id, franchise, normalize_player_name(player_name))
        if key in seen:
            raise ValueError(f"participation row {row_number}: duplicate match/franchise/player")
        seen.add(key)
        result.append({
            "match_id": match_id, "season": season, "franchise": franchise,
            "player_name": player_name, "played": played,
        })
    return result


def _get_team(db: Session, name: str) -> Team:
    team = db.scalar(select(Team).where(Team.name == name))
    if team is None:
        team = Team(name=name)
        db.add(team)
        db.flush()
    return team


def _get_player(
    db: Session,
    name: str,
    player_index: dict[str, dict[int, Player]],
    alias_index: dict[str, int],
) -> Player:
    alias_norm = normalize_player_name(name)
    if alias_norm in alias_index:
        player = db.get(Player, alias_index[alias_norm])
        if player is None:
            raise ValueError(f"player alias {name!r} references a missing player")
        return player

    canonical_name = _player_name_aliases().get(alias_norm, name)
    candidates = {}
    for key in {alias_norm, normalize_player_name(canonical_name)}:
        candidates.update(player_index.get(key, {}))
    if len(candidates) > 1:
        raise ValueError(f"player name {name!r} matches multiple existing player records")
    if candidates:
        player = next(iter(candidates.values()))
    else:
        player = Player(
            name=canonical_name,
            short_name=name if alias_norm != normalize_player_name(canonical_name) else None,
        )
        db.add(player)
        db.flush()

    for indexed_name in (player.name, player.short_name):
        if indexed_name:
            player_index.setdefault(normalize_player_name(indexed_name), {})[player.id] = player
    if alias_norm != normalize_player_name(player.name):
        db.add(PlayerNameAlias(alias_norm=alias_norm, alias_name=name, player_id=player.id))
        db.flush()
        alias_index[alias_norm] = player.id
    return player


def import_squads(
    db: Session,
    roster_rows: list[dict[str, str]] | None = None,
    participation_rows: list[dict[str, str]] | None = None,
) -> dict[str, int]:
    """Validate all supplied rows before writing; caller owns the transaction."""
    if roster_rows is None and participation_rows is None:
        raise ValueError("provide a squad CSV, a participation CSV, or both")
    rosters = _roster_rows(roster_rows) if roster_rows is not None else []
    participations = _participation_rows(participation_rows) if participation_rows is not None else []

    teams = {name: _get_team(db, name) for name in {r["franchise"] for r in rosters + participations}}
    player_index: dict[str, dict[int, Player]] = {}
    for player in db.scalars(select(Player)).all():
        for indexed_name in (player.name, player.short_name):
            if indexed_name:
                player_index.setdefault(normalize_player_name(indexed_name), {})[player.id] = player
    alias_index = {
        alias.alias_norm: alias.player_id for alias in db.scalars(select(PlayerNameAlias)).all()
    }
    player_names = {r["name"] for r in rosters} | {r["player_name"] for r in participations}
    players = {
        name: _get_player(db, name, player_index, alias_index)
        for name in sorted(player_names, key=normalize_player_name)
    }

    roster_lookup = {}
    seen_rosters = set()
    seen_participations = set()
    for row in rosters:
        team = teams[row["franchise"]]
        player = players[row["name"]]
        key = (team.id, row["season"], player.id)
        if key in seen_rosters:
            raise ValueError(
                f"multiple squad names resolve to the same player record: {player.name} / "
                f"{row['franchise']} / {row['season']}"
            )
        seen_rosters.add(key)
        existing = db.scalar(select(FranchiseSeasonSquad).where(
            FranchiseSeasonSquad.franchise_id == team.id,
            FranchiseSeasonSquad.season == row["season"],
            FranchiseSeasonSquad.player_id == player.id,
        ))
        if existing is None:
            existing = FranchiseSeasonSquad(
                franchise_id=team.id, season=row["season"], player_id=player.id,
                played_in_season=False,
            )
            db.add(existing)
        existing.role = row["role"]
        existing.acquisition_type = row["acquisition"]
        existing.price_inr = row["price"]
        existing.franchise_code = row["franchise_code"]
        existing.played_in_season = row["played"]
        existing.jersey_photo_url = row["photo_url"]
        existing.photo_source_type = row["photo_type"]
        existing.jersey_primary_hex = row["primary"]
        existing.jersey_secondary_hex = row["secondary"]
        existing.roster_verification_status = row["verification_status"]
        existing.photo_source_url = None
        existing.roster_source_url = ""
        roster_lookup[key] = (existing, row)
    db.flush()

    for row in participations:
        team, player = teams[row["franchise"]], players[row["player_name"]]
        participation_key = (row["match_id"], team.id, row["season"], player.id)
        if participation_key in seen_participations:
            raise ValueError(
                f"multiple participation names resolve to the same player record: "
                f"{player.name} / {row['match_id']} / {row['franchise']}"
            )
        seen_participations.add(participation_key)
        squad_key = (team.id, row["season"], player.id)
        squad = roster_lookup.get(squad_key, (None, None))[0]
        if squad is None:
            squad = db.scalar(select(FranchiseSeasonSquad).where(
                FranchiseSeasonSquad.franchise_id == team.id,
                FranchiseSeasonSquad.season == row["season"],
                FranchiseSeasonSquad.player_id == player.id,
            ))
        if squad is None:
            raise ValueError(
                f"participation references a player absent from the squad: "
                f"{row['player_name']} / {row['franchise']} / {row['season']}"
            )
        current = db.scalar(select(MatchParticipation).where(
            MatchParticipation.match_id == row["match_id"],
            MatchParticipation.franchise_id == team.id,
            MatchParticipation.player_id == player.id,
        ))
        if current is None:
            current = MatchParticipation(
                match_id=row["match_id"], season=row["season"], franchise_id=team.id,
                player_id=player.id, played_flag=row["played"],
            )
            db.add(current)
        elif current.season != row["season"]:
            raise ValueError(f"match {row['match_id']} has conflicting season values")
        else:
            current.played_flag = row["played"]

    affected = {(teams[r["franchise"]].id, r["season"], players[r["player_name"]].id) for r in participations}
    for franchise_id, season, player_id in affected:
        squad = db.scalar(select(FranchiseSeasonSquad).where(
            FranchiseSeasonSquad.franchise_id == franchise_id,
            FranchiseSeasonSquad.season == season,
            FranchiseSeasonSquad.player_id == player_id,
        ))
        if squad is not None:
            played = db.scalar(select(MatchParticipation.id).where(
                MatchParticipation.franchise_id == franchise_id,
                MatchParticipation.season == season,
                MatchParticipation.player_id == player_id,
                MatchParticipation.played_flag.is_(True),
            ).limit(1))
            squad.played_in_season = played is not None
            declared = roster_lookup.get((franchise_id, season, player_id))
            if declared is not None and declared[1]["played"] != squad.played_in_season:
                raise ValueError(
                    f"played_in_season for {db.get(Player, player_id).name} disagrees with "
                    "the supplied match participation records"
                )
    db.flush()

    return {"squads": len(rosters), "participations": len(participations)}


def list_squads(
    db: Session,
    *,
    season: int | None = None,
    franchise_name: str | None = None,
    played_only: bool = False,
    limit: int = 500,
    offset: int = 0,
) -> dict:
    stmt = select(FranchiseSeasonSquad, Player.name, Team.name).join(
        Player, Player.id == FranchiseSeasonSquad.player_id
    ).join(Team, Team.id == FranchiseSeasonSquad.franchise_id)
    conditions = []
    if season is not None:
        conditions.append(FranchiseSeasonSquad.season == season)
    if franchise_name:
        franchise = _franchise(franchise_name)
        conditions.append(Team.name == franchise)
    if played_only:
        conditions.append(FranchiseSeasonSquad.played_in_season.is_(True))
    if conditions:
        stmt = stmt.where(*conditions)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(
        FranchiseSeasonSquad.season.desc(), Team.name, Player.name
    ).offset(offset).limit(limit)).all()
    return {
        "items": [{
            "player_id": squad.player_id,
            "franchise_id": squad.franchise_id,
            "franchise_name": franchise,
            "season": squad.season,
            "player_name": player,
            "franchise_code": squad.franchise_code or franchise_code_for(franchise, squad.season),
            "role": squad.role,
            "acquisition_type": squad.acquisition_type,
            "price_inr": squad.price_inr,
            "played_in_season": squad.played_in_season,
            "jersey_photo_url": squad.jersey_photo_url,
            "photo_source_type": squad.photo_source_type,
            "jersey_primary_hex": squad.jersey_primary_hex or franchise_palette(franchise)[0],
            "jersey_secondary_hex": squad.jersey_secondary_hex or franchise_palette(franchise)[1],
            "roster_verification_status": squad.roster_verification_status or "unverified",
        } for squad, player, franchise in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def squad_coverage(db: Session) -> dict:
    counts = {
        (franchise_id, season): count
        for franchise_id, season, count in db.execute(
            select(
                FranchiseSeasonSquad.franchise_id,
                FranchiseSeasonSquad.season,
                func.count(FranchiseSeasonSquad.id),
            ).group_by(FranchiseSeasonSquad.franchise_id, FranchiseSeasonSquad.season)
        )
    }
    team_ids = {team.name: team.id for team in db.scalars(select(Team)).all()}
    rows = []
    for franchise, seasons in FRANCHISE_SEASONS.items():
        franchise_id = team_ids.get(franchise)
        for season in sorted(seasons):
            count = counts.get((franchise_id, season), 0) if franchise_id is not None else 0
            rows.append({
                "franchise_name": franchise,
                "season": season,
                "squad_rows": count,
                "status": "unpopulated" if count == 0 else "unverified",
            })
    missing = [row for row in rows if row["status"] == "unpopulated"]
    unverified = len(rows) - len(missing)
    return {
        "expected_franchise_seasons": len(rows),
        "unpopulated": len(missing),
        "unverified": unverified,
        "complete": 0,
        "missing_items": missing,
    }
