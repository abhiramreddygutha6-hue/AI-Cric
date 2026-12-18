"""Fill in full player names and photos.

Cricsheet only has short names such as "H Rana". This script:
  1. downloads Cricsheet's people register (it links each player to an ESPNcricinfo id),
  2. asks Wikidata for the full name and, where one exists, a Wikimedia Commons photo for each id,
  3. saves them on the player (the short name is kept, so nothing is lost),
  4. applies the corrections in data/player_names.csv last, so they always win.

Run from the backend folder:
    python -m app.cli_profiles --overrides-only      only apply data/player_names.csv (instant, no internet)
    python -m app.cli_profiles --dry-run --limit 40  preview the internet lookup, changes nothing
    python -m app.cli_profiles                       lookup for everyone (needs internet), then the corrections
    python -m app.cli_profiles --list-short 40       show the busiest players who still have initials as a name
Photos come from Wikimedia Commons and need attribution; the app shows a credit link on the player page.
Not every player has a Wikidata entry or a photo; add the rest to data/player_names.csv.
"""
import argparse
import csv
import io
import json
import os
import re
import time
import urllib.parse
import urllib.request

from sqlalchemy import select

from app.database import Base, SessionLocal, engine
from app.migrate import ensure_schema
from app.models import Player
from app.services.profile_tools import apply_overrides, looks_like_initials

UA = "AiCric/1.0 (student cricket analytics project)"
PEOPLE_URL = "https://cricsheet.org/register/people.csv"
SPARQL_URL = "https://query.wikidata.org/sparql"
FILE_URL = "https://commons.wikimedia.org/wiki/Special:FilePath/{}?width=300"
PAGE_URL = "https://commons.wikimedia.org/wiki/File:{}"
OVERRIDES = os.path.join("..", "data", "player_names.csv")
UNMATCHED = os.path.join("..", "data", "players_unmatched.csv")


def fetch(url, data=None, headers=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def cricinfo_ids():
    """{cricsheet identifier: [ESPNcricinfo ids]}"""
    text = fetch(PEOPLE_URL).decode("utf-8-sig")
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        ids = [i for i in (row.get("key_cricinfo"), row.get("key_cricinfo_2")) if i]
        if ids:
            out[row["identifier"]] = ids
    return out


def ask_wikidata(ids):
    """{cricinfo id: {label, image}} using Wikidata property P2697 (ESPNcricinfo.com player ID)."""
    values = " ".join(f'"{i}"' for i in ids)
    query = f"""SELECT ?cid ?itemLabel ?image ?scLabel WHERE {{
      VALUES ?cid {{ {values} }}
      ?item wdt:P2697 ?cid .
      OPTIONAL {{ ?item wdt:P18 ?image . }}
      OPTIONAL {{ ?item wdt:P1532 ?sc . }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
    }}"""
    body = urllib.parse.urlencode({"query": query, "format": "json"}).encode()
    raw = fetch(SPARQL_URL, data=body, headers={"Accept": "application/sparql-results+json",
                                                 "Content-Type": "application/x-www-form-urlencoded"})
    found = {}
    for b in json.loads(raw)["results"]["bindings"]:
        cid = b["cid"]["value"]
        entry = found.setdefault(cid, {"label": b.get("itemLabel", {}).get("value", ""), "image": None, "countries": set()})
        sc = b.get("scLabel", {}).get("value")
        if sc and good_label(sc):
            entry["countries"].add(sc)
        if b.get("image") and not entry["image"]:
            entry["image"] = b["image"]["value"]
    return found


def good_label(label):
    return bool(label) and not re.fullmatch(r"Q\d+", label)


def photo_fields(image_url):
    filename = urllib.parse.unquote(image_url.rsplit("/", 1)[-1])
    return FILE_URL.format(urllib.parse.quote(filename)), PAGE_URL.format(urllib.parse.quote(filename))


def read_overrides():
    if not os.path.exists(OVERRIDES):
        print(f"No corrections file found at {OVERRIDES}.")
        return []
    with open(OVERRIDES, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def list_short(db, top):
    from app.routes.roles import _compute_roles
    roles = _compute_roles(db)
    players = db.scalars(select(Player)).all()
    short = [p for p in players if looks_like_initials(p.name)]
    short.sort(key=lambda p: -((roles.get(p.id) or {}).get("balls_faced", 0) + (roles.get(p.id) or {}).get("balls_bowled", 0)))
    print(f"{len(short)} players still show initials. The {min(top, len(short))} busiest:")
    for p in short[:top]:
        r = roles.get(p.id) or {}
        print(f"  {p.name:<24} {r.get('balls_faced', 0) + r.get('balls_bowled', 0)} balls")
    print(f"\nAdd a line for each to {OVERRIDES}:  key,full_name,photo_url,credit   (key = the name shown above)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="show what would change, save nothing")
    ap.add_argument("--limit", type=int, default=None, help="only look at the first N players (for a test run)")
    ap.add_argument("--overrides-only", action="store_true", help="only apply data/player_names.csv; no internet needed")
    ap.add_argument("--list-short", type=int, default=None, metavar="N", help="list the busiest players who still have initials")
    args = ap.parse_args()

    Base.metadata.create_all(bind=engine)
    ensure_schema(engine)
    with SessionLocal() as db:
        if args.list_short:
            list_short(db, args.list_short)
            return
        players = db.scalars(select(Player).order_by(Player.id)).all()
        if args.limit:
            players = players[: args.limit]

        renamed = photos = flagged = 0
        unmatched, preview = [], []
        if not args.overrides_only:
            with_ids = [p for p in players if p.cricsheet_id]
            print(f"{len(with_ids)} players to look up. Downloading the Cricsheet register...")
            register = cricinfo_ids()
            wanted = sorted({cid for p in with_ids for cid in register.get(p.cricsheet_id, [])})
            print(f"{len(wanted)} have an ESPNcricinfo id. Asking Wikidata (this takes a minute or two)...")
            found = {}
            for i in range(0, len(wanted), 80):
                found.update(ask_wikidata(wanted[i:i + 80]))
                print(f"  looked up {min(i + 80, len(wanted))} of {len(wanted)}")
                time.sleep(1.5)  # be polite to the free service
            for p in with_ids:
                infos = [found[c] for c in register.get(p.cricsheet_id, []) if c in found]
                label = next((i["label"] for i in infos if good_label(i["label"])), None)
                image = next((i["image"] for i in infos if i["image"]), None)
                countries = set().union(*[i["countries"] for i in infos]) if infos else set()
                if countries and p.is_overseas is None:  # Wikidata's "country for sport"; India means a domestic player
                    p.country = "India" if "India" in countries else sorted(countries)[0]
                    p.is_overseas = "India" not in countries
                    flagged += 1
                if not label and not image and not countries:
                    unmatched.append([p.cricsheet_id, p.short_name or p.name])
                    continue
                if not p.short_name:
                    p.short_name = p.name
                if label and label != p.name:
                    preview.append(f"{p.short_name} -> {label}")
                    p.name = label
                    renamed += 1
                if image and not p.photo_url:
                    p.photo_url, p.photo_credit = photo_fields(image)
                    photos += 1

        applied = apply_overrides(players, read_overrides())
        print(f"\nInternet lookup: renamed {renamed}, added {photos} photos, nationality set for {flagged}, {len(unmatched)} not found on Wikidata.")
        print(f"Your corrections file: applied {len(applied)} names.")
        for line in (preview + applied)[:20]:
            print("  e.g.", line)
        if args.dry_run:
            db.rollback()
            print("Dry run: nothing was saved.")
        else:
            db.commit()
            if not args.overrides_only:
                with open(UNMATCHED, "w", newline="", encoding="utf-8") as f:
                    csv.writer(f).writerows([["identifier", "short_name"], *unmatched])
                print(f"Saved. Players not found are listed in {UNMATCHED}.")
            else:
                print("Saved. Restart the backend and refresh the page.")


if __name__ == "__main__":
    main()
