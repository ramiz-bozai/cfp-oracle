#!/usr/bin/env python3
"""Fetch and cache all FBS regular-season games (2014-2026) from ESPN's public scoreboard API.

Saves one JSON file per season under research/schedule-strength/data/games_<season>.json.
Each record contains only objective game facts (event id, UTC kickoff date, neutralSite flag,
home/away team id, abbr, name, and final score) for completed regular-season games (seasontype=2).
"""
import concurrent.futures
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
SITE = "https://site.api.espn.com/apis/site/v2/sports/football/college-football"
SEASONS = list(range(2014, 2027))
MAX_WEEK = 18


def fetch_json(url: str, retries: int = 5) -> dict:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read())
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {url}")


def fetch_week(season: int, week: int) -> list[dict]:
    url = f"{SITE}/scoreboard?seasontype=2&week={week}&dates={season}&groups=80&limit=200"
    data = fetch_json(url)
    out = []
    for ev in data.get("events", []):
        comps = ev.get("competitions", [])
        if not comps:
            continue
        c = comps[0]
        if not c.get("status", {}).get("type", {}).get("completed"):
            continue
        competitors = c.get("competitors", [])
        home = next((x for x in competitors if x.get("homeAway") == "home"), None)
        away = next((x for x in competitors if x.get("homeAway") == "away"), None)
        if not home or not away:
            continue
        if home.get("score") is None or away.get("score") is None:
            continue
        try:
            hs = int(home["score"])
            as_ = int(away["score"])
        except (ValueError, TypeError):
            continue
        out.append({
            "id": str(ev["id"]),
            "season": season,
            "week": week,
            "date": ev["date"],
            "neutral": bool(c.get("neutralSite", False)),
            "homeId": str(home["team"]["id"]),
            "homeAbbr": home["team"].get("abbreviation", ""),
            "homeName": home["team"].get("location") or home["team"].get("displayName", ""),
            "homeScore": hs,
            "awayId": str(away["team"]["id"]),
            "awayAbbr": away["team"].get("abbreviation", ""),
            "awayName": away["team"].get("location") or away["team"].get("displayName", ""),
            "awayScore": as_,
        })
    return out


def collect_season(season: int) -> list[dict]:
    out_path = DATA_DIR / f"games_{season}.json"
    if out_path.exists():
        return json.loads(out_path.read_text())

    by_id: dict[str, dict] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        futs = {ex.submit(fetch_week, season, w): w for w in range(1, MAX_WEEK + 1)}
        for fut in concurrent.futures.as_completed(futs):
            for g in fut.result():
                by_id[g["id"]] = g

    games = sorted(by_id.values(), key=lambda g: (g["date"], g["id"]))
    out_path.write_text(json.dumps(games, indent=2) + "\n")
    return games


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for season in SEASONS:
        games = collect_season(season)
        print(f"{season}: {len(games)} regular-season FBS games")


if __name__ == "__main__":
    main()
