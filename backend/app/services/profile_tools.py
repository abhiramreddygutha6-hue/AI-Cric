"""Helpers for player names and corrections. Pure Python, no database."""
import re


def looks_like_initials(name):
    """True for scorecard-style names such as 'H Rana' or 'RG Sharma'."""
    return bool(re.match(r"^[A-Z]{1,3}\s+\S", name or ""))


def apply_overrides(players, rows):
    """players: objects with cricsheet_id, short_name, name, photo_url, photo_credit.
    rows: dicts with key, full_name, photo_url, credit. A key is a Cricsheet id or the scorecard name (V Kohli).
    Changes the players and returns a list of 'old -> new' descriptions."""
    by_key = {}
    for p in players:
        if p.cricsheet_id:
            by_key[p.cricsheet_id.lower()] = p
    for p in players:
        by_key.setdefault((p.short_name or p.name).strip().lower(), p)
    changes = []
    for row in rows:
        p = by_key.get((row.get("key") or "").strip().lower())
        if not p:
            continue
        full = (row.get("full_name") or "").strip()
        if full and full != p.name:
            changes.append(f"{p.short_name or p.name} -> {full}")
            p.name = full
        flag = (row.get("overseas") or "").strip().lower()
        if flag in ("yes", "y", "true", "1"):
            p.is_overseas = True
        elif flag in ("no", "n", "false", "0"):
            p.is_overseas = False
        photo = (row.get("photo_url") or "").strip()
        if photo:
            p.photo_url, p.photo_credit = photo, (row.get("credit") or "").strip() or None
    return changes
