"""Read squad lists written (or pasted) as plain text. Pure Python, no database. See data/squads/README.txt."""
import re

from app.services.franchises import canonical_team


def _clean_name(raw):
    name = raw.strip()
    overseas = False
    while name.startswith("*"):
        overseas, name = True, name[1:].strip()
    captain = bool(re.search(r"\(\s*(c|captain)\s*\)", name, re.I))
    name = re.sub(r"\([^)]*\)", "", name)
    name = re.sub(r"\s+", " ", name).strip(" .*\t")
    return name, overseas, captain


def _price(text):
    try:
        return float(re.sub(r"[^\d.]", "", text))
    except ValueError:
        return None


def parse_squad_text(text):
    """Returns (blocks, errors). Each block: {season, team, players:[{name, overseas, captain, price_cr, acquired}]}."""
    blocks, index, errors = [], {}, []
    season = team = None
    for n, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith((";", "//")):
            continue
        if line.startswith("##"):
            team = canonical_team(line[2:].strip())
            continue
        if line.startswith("#"):
            m = re.match(r"#\s*(\d{4})\b", line)
            if m:
                season, team = int(m.group(1)), None
            else:
                errors.append(f"line {n}: expected '# 2026' for a season, got '{line}'")
            continue
        if season is None or team is None:
            errors.append(f"line {n}: a player appears before the season or team heading: '{line[:40]}'")
            continue
        entries = []
        if "|" in line:
            parts = [p.strip() for p in line.split("|")]
            entries.append((parts[0], _price(parts[1]) if len(parts) > 1 and parts[1] else None,
                            parts[2].lower() if len(parts) > 2 and parts[2] else None))
            if len(parts) > 1 and parts[1] and entries[0][1] is None:
                errors.append(f"line {n}: could not read the price '{parts[1]}'")
        else:
            entries = [(piece, None, None) for piece in line.split(",")]
        for raw_name, price, acquired in entries:
            name, overseas, captain = _clean_name(raw_name)
            if not name:
                continue
            key = (season, team)
            if key not in index:
                index[key] = {"season": season, "team": team, "players": []}
                blocks.append(index[key])
            index[key]["players"].append({"name": name, "overseas": overseas, "captain": captain,
                                          "price_cr": price, "acquired": acquired})
    return blocks, errors
