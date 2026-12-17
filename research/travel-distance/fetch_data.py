#!/usr/bin/env python3
"""Fetch and cache ESPN game venue metadata (487 games) and team home venue metadata (137 teams).

Saves raw API extracts into research/travel-distance/data/ so downstream steps are reproducible
and offline-runnable once cached.
"""
import concurrent.futures
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {"User-Agent": "cfp-oracle-travel-distance-research/1.0"}


def fetch_json(url: str, retries: int = 4) -> dict:
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            last_err = e
            time.sleep(0.5 * (2 ** attempt))
    raise RuntimeError(f"Failed to fetch {url}: {last_err}")


def fetch_game_venue(game_id: str) -> tuple[str, dict]:
    url = f"https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event={game_id}"
    data = fetch_json(url)
    venue = (data.get("gameInfo") or {}).get("venue") or {}
    comp = ((data.get("header") or {}).get("competitions") or [{}])[0]
    return game_id, {
        "venue_id": str(venue.get("id")) if venue.get("id") is not None else None,
        "fullName": venue.get("fullName"),
        "address": venue.get("address") or {},
        "indoor": venue.get("indoor"),
        "grass": venue.get("grass"),
        "neutralSite": comp.get("neutralSite"),
    }


def fetch_team_venue(team_id: str) -> tuple[str, dict]:
    url = f"https://sports.core.api.espn.com/v2/sports/football/leagues/college-football/teams/{team_id}"
    data = fetch_json(url)
    venue = data.get("venue") or {}
    return team_id, {
        "displayName": data.get("displayName"),
        "location": data.get("location"),
        "abbreviation": data.get("abbreviation"),
        "venue_id": str(venue.get("id")) if venue.get("id") is not None else None,
        "venue_fullName": venue.get("fullName"),
        "address": venue.get("address") or {},
    }


def main():
    history = json.loads((ROOT / "src/data/history.json").read_text())
    game_ids = [str(g["id"]) for g in history]
    team_ids = sorted({str(g[side]["id"]) for g in history for side in ("home", "away")})

    game_cache_path = DATA_DIR / "espn_game_venues.json"
    team_cache_path = DATA_DIR / "espn_team_venues.json"

    game_venues = json.loads(game_cache_path.read_text()) if game_cache_path.exists() else {}
    team_venues = json.loads(team_cache_path.read_text()) if team_cache_path.exists() else {}

    missing_games = [gid for gid in game_ids if gid not in game_venues]
    missing_teams = [tid for tid in team_ids if tid not in team_venues]

    print(f"Games: {len(game_ids)} total, {len(missing_games)} to fetch")
    print(f"Teams: {len(team_ids)} total, {len(missing_teams)} to fetch")

    if missing_teams:
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
            futs = [ex.submit(fetch_team_venue, tid) for tid in missing_teams]
            for i, fut in enumerate(concurrent.futures.as_completed(futs), 1):
                tid, info = fut.result()
                team_venues[tid] = info
                if i % 30 == 0 or i == len(missing_teams):
                    print(f"  teams: {i}/{len(missing_teams)}")
        team_cache_path.write_text(json.dumps(dict(sorted(team_venues.items())), indent=2) + "\n")

    if missing_games:
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
            futs = [ex.submit(fetch_game_venue, gid) for gid in missing_games]
            for i, fut in enumerate(concurrent.futures.as_completed(futs), 1):
                gid, info = fut.result()
                game_venues[gid] = info
                if i % 50 == 0 or i == len(missing_games):
                    print(f"  games: {i}/{len(missing_games)}")
        game_cache_path.write_text(json.dumps(dict(sorted(game_venues.items())), indent=2) + "\n")

    # Summary checks
    empty_game_addr = [gid for gid, v in game_venues.items() if not (v.get("address") or {}).get("city")]
    empty_team_addr = [tid for tid, v in team_venues.items() if not (v.get("address") or {}).get("city")]
    print(f"Done. Games missing venue city: {len(empty_game_addr)} {empty_game_addr[:10]}")
    print(f"Done. Teams missing home city: {len(empty_team_addr)} {empty_team_addr[:10]}")


if __name__ == "__main__":
    main()
