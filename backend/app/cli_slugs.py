"""Print the image file names the app looks for, for the most active players.
Put a licensed image with that name in frontend/public/players/ and it replaces the initials circle.
Run from the backend folder:  python -m app.cli_slugs 50"""
import re
import sys
from sqlalchemy import select
from app.database import SessionLocal
from app.models import Player
from app.routes.roles import _compute_roles


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def main():
    top = int(sys.argv[1]) if len(sys.argv) > 1 else 50
    with SessionLocal() as db:
        roles = _compute_roles(db)
        names = dict(db.execute(select(Player.id, Player.name)).all())
    ranked = sorted(roles, key=lambda p: roles[p]["balls_faced"] + roles[p]["balls_bowled"], reverse=True)[:top]
    for pid in ranked:
        print(f"{slug(names.get(pid, '?'))}.png    {names.get(pid, '?')}")


if __name__ == "__main__":
    main()
