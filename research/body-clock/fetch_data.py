#!/usr/bin/env python3
"""Fetch and cache venue metadata for all 487 history.json games and team metadata for all 137 teams from ESPN."""
import concurrent.futures
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {"User-Agent": "Mozilla/5.0 (cfp-oracle body-clock research)"}


def fetch_json(url, retries=3):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            if attempt == retries - 1:
                return {"_error": str(e)}
            time.sleep(0.5 * (attempt + 1))


def fetch_game_venue(game):
    gid = game["id"]
    url = f"https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event={gid}"
    data = fetch_json(url)
    if "_error" in data:
        return gid, {"error": data["_error"]}
    gi = data.get("gameInfo") or {}
    venue = gi.get("venue") or {}
    addr = venue.get("address") or {}
    # Also grab header competition date just to cross-check UTC kickoff if needed
    header = data.get("header") or {}
    comps = header.get("competitions") or []
    comp_date = comps[0].get("date") if comps else None
    neutral = comps[0].get("neutralSite") if comps else None
    return gid, {
        "venue_id": venue.get("id"),
        "fullName": venue.get("fullName"),
        "city": addr.get("city"),
        "state": addr.get("state"),
        "zipCode": addr.get("zipCode"),
        "country": addr.get("country"),
        "espn_date": comp_date,
        "espn_neutral": neutral,
    }


def fetch_team_info(tid):
    url = f"https://sports.core.api.espn.com/v2/sports/football/leagues/college-football/teams/{tid}"
    data = fetch_json(url)
    if "_error" in data:
        return tid, {"error": data["_error"]}
    venue = data.get("venue") or {}
    addr = venue.get("address") or {}
    return tid, {
        "id": str(tid),
        "displayName": data.get("displayName"),
        "location": data.get("location"),
        "abbreviation": data.get("abbreviation"),
        "venue_id": venue.get("id"),
        "venue_name": venue.get("fullName"),
        "city": addr.get("city"),
        "state": addr.get("state"),
        "zipCode": addr.get("zipCode"),
        "country": addr.get("country"),
    }


def main():
    history = json.loads((ROOT / "src/data/history.json").read_text())

    venues_path = DATA_DIR / "game_venues.json"
    if venues_path.exists():
        game_venues = json.loads(venues_path.read_text())
    else:
        game_venues = {}

    todo_games = [g for g in history if g["id"] not in game_venues or "error" in game_venues[g["id"]]]
    print(f"Fetching venues for {len(todo_games)} / {len(history)} games...")
    if todo_games:
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
            for gid, info in ex.map(fetch_game_venue, todo_games):
                game_venues[gid] = info
        venues_path.write_text(json.dumps(game_venues, indent=2, sort_keys=True) + "\n")

    missing_v = [gid for gid, v in game_venues.items() if not v.get("city") and not v.get("fullName")]
    print(f"Game venues cached: {len(game_venues)}, missing city & name: {len(missing_v)}")

    team_ids = sorted({g[side]["id"] for g in history for side in ("home", "away")})
    teams_path = DATA_DIR / "team_locations.json"
    if teams_path.exists():
        team_locs = json.loads(teams_path.read_text())
    else:
        team_locs = {}

    todo_teams = [tid for tid in team_ids if tid not in team_locs or "error" in team_locs[tid]]
    print(f"Fetching info for {len(todo_teams)} / {len(team_ids)} teams...")
    if todo_teams:
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
            for tid, info in ex.map(fetch_team_info, todo_teams):
                team_locs[tid] = info
        teams_path.write_text(json.dumps(team_locs, indent=2, sort_keys=True) + "\n")

    missing_t = [tid for tid, t in team_locs.items() if not t.get("city")]
    print(f"Team locations cached: {len(team_locs)}, missing city: {len(missing_t)}")


if __name__ == "__main__":
    main()
