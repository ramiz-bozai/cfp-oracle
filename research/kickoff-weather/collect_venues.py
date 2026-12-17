#!/usr/bin/env python3
"""Step 1: Collect venue metadata for all 487 games in history.json and all teams from ESPN API."""
import concurrent.futures
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {"User-Agent": "Mozilla/5.0 (cfp-oracle-research)"}


def fetch_json(url, retries=3):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read())
        except Exception as e:
            if attempt == retries - 1:
                return {"_error": str(e)}
            time.sleep(0.5 * (attempt + 1))


def main():
    games = json.loads((ROOT / "src/data/history.json").read_text())
    print(f"Loaded {len(games)} games from history.json")

    # 1. Fetch game venues from ESPN summary API
    game_venues_path = DATA_DIR / "game_venues.json"
    game_venues = json.loads(game_venues_path.read_text()) if game_venues_path.exists() else {}

    missing_games = [g for g in games if g["id"] not in game_venues or "_error" in game_venues[g["id"]]]
    print(f"Fetching ESPN summary for {len(missing_games)} games...")

    def fetch_game(g):
        gid = g["id"]
        url = f"https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event={gid}"
        d = fetch_json(url)
        if "_error" in d:
            return gid, d
        gi = d.get("gameInfo") or {}
        venue = gi.get("venue") or {}
        # Fallback to header competitions venue if gameInfo.venue missing
        if not venue:
            comps = (d.get("header") or {}).get("competitions") or []
            if comps:
                venue = comps[0].get("venue") or {}
        return gid, {
            "id": str(venue.get("id")) if venue.get("id") is not None else None,
            "fullName": venue.get("fullName"),
            "address": venue.get("address") or {},
            "grass": venue.get("grass"),
            "indoor": venue.get("indoor"),
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        for i, (gid, info) in enumerate(ex.map(fetch_game, missing_games), 1):
            game_venues[gid] = info
            if i % 100 == 0 or i == len(missing_games):
                print(f"  Games fetched: {i}/{len(missing_games)}")
                game_venues_path.write_text(json.dumps(game_venues, indent=2))

    game_venues_path.write_text(json.dumps(game_venues, indent=2))
    errors = [gid for gid, v in game_venues.items() if "_error" in v or not v.get("id")]
    print(f"Game venues collected: {len(game_venues)}, missing/error: {len(errors)}")
    if errors:
        print("  Sample errors:", errors[:10])

    # 2. Fetch core venue details (for authoritative `indoor` flag)
    venue_ids = sorted({v["id"] for v in game_venues.values() if v.get("id")})
    venue_details_path = DATA_DIR / "venue_details.json"
    venue_details = json.loads(venue_details_path.read_text()) if venue_details_path.exists() else {}

    missing_venues = [vid for vid in venue_ids if vid not in venue_details or "_error" in venue_details[vid]]
    print(f"Fetching core venue details for {len(missing_venues)}/{len(venue_ids)} unique venues...")

    def fetch_venue(vid):
        url = f"https://sports.core.api.espn.com/v2/sports/football/leagues/college-football/venues/{vid}"
        d = fetch_json(url)
        if "_error" in d:
            return vid, d
        return vid, {
            "id": str(d.get("id", vid)),
            "fullName": d.get("fullName"),
            "address": d.get("address") or {},
            "indoor": d.get("indoor"),
            "grass": d.get("grass"),
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        for vid, info in ex.map(fetch_venue, missing_venues):
            venue_details[vid] = info

    venue_details_path.write_text(json.dumps(venue_details, indent=2))
    print(f"Venue details collected: {len(venue_details)}")

    # 3. Fetch team home venues for all unique teams in history.json + current bracket
    team_ids = set()
    for g in games:
        team_ids.add(str(g["home"]["id"]))
        team_ids.add(str(g["away"]["id"]))
    # Also ensure all 12 bracket teams from bracket.ts are included
    for tid in ["61", "254", "87", "154", "251", "2633", "2390", "252", "84", "2641", "2294", "68"]:
        team_ids.add(tid)

    team_venues_path = DATA_DIR / "team_venues.json"
    team_venues = json.loads(team_venues_path.read_text()) if team_venues_path.exists() else {}
    missing_teams = [tid for tid in sorted(team_ids) if tid not in team_venues or "_error" in team_venues[tid]]
    print(f"Fetching team home venues for {len(missing_teams)}/{len(team_ids)} unique teams...")

    def fetch_team(tid):
        url = f"https://sports.core.api.espn.com/v2/sports/football/leagues/college-football/teams/{tid}"
        d = fetch_json(url)
        if "_error" in d:
            return tid, d
        v = d.get("venue") or {}
        return tid, {
            "id": tid,
            "location": d.get("location"),
            "name": d.get("name"),
            "abbreviation": d.get("abbreviation"),
            "venueId": str(v.get("id")) if v.get("id") is not None else None,
            "venueName": v.get("fullName"),
            "address": v.get("address") or {},
            "indoor": v.get("indoor"),
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
        for tid, info in ex.map(fetch_team, missing_teams):
            team_venues[tid] = info

    team_venues_path.write_text(json.dumps(team_venues, indent=2))
    t_errors = [tid for tid, v in team_venues.items() if "_error" in v or not (v.get("address") or {}).get("city")]
    print(f"Team venues collected: {len(team_venues)}, missing city/error: {len(t_errors)}")
    if t_errors:
        print("  Team errors:", t_errors)


if __name__ == "__main__":
    main()
