#!/usr/bin/env python3
"""Collect and cache ESPN team opponent stats and bowl boxscores for Defense Travels lens.

Caches raw extracted stats in research/defense-travels/data/:
  - espn_team_stats.json: per-(season, team_id) own and opponent season totals from ESPN site API
  - espn_bowl_boxscores.json: per-event boxscore totals for all 487 games in src/data/history.json

Why both? ESPN's site.api.espn.com team statistics endpoint returns full-season totals
(including postseason games) for completed seasons. Caching the 487 bowl boxscores lets us
subtract postseason game yards/plays/points/turnovers from full-season opponent totals to
recover strictly pre-bowl regular-season defensive efficiency (zero lookahead).
"""
import concurrent.futures
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"
TEAM_STATS_PATH = DATA_DIR / "espn_team_stats.json"
BOXSCORES_PATH = DATA_DIR / "espn_bowl_boxscores.json"

SITE = "https://site.api.espn.com/apis/site/v2/sports/football/college-football"
CURRENT_TEAM_IDS = ["61", "254", "87", "154", "251", "2633", "2390", "252", "84", "2641", "2294", "68"]

KEEP_STATS = {
    "passing.teamGamesPlayed",
    "passing.totalPoints",
    "passing.totalPointsPerGame",
    "passing.yardsPerGame",
    "passing.netPassingYards",
    "passing.passingYards",
    "passing.passingAttempts",
    "passing.yardsPerPassAttempt",
    "passing.interceptions",
    "rushing.rushingAttempts",
    "rushing.rushingYards",
    "rushing.yardsPerRushAttempt",
    "rushing.totalYards",
    "rushing.totalOffensivePlays",
    "miscellaneous.totalTakeaways",
    "miscellaneous.totalGiveaways",
    "miscellaneous.turnOverDifferential",
    "miscellaneous.thirdDownConvs",
    "miscellaneous.thirdDownAttempts",
    "miscellaneous.thirdDownConvPct",
    "defensive.sacks",
    "defensive.tacklesForLoss",
    "defensiveInterceptions.interceptions",
    "general.fumblesRecovered",
    "general.fumblesLost",
    "general.gamesPlayed",
}


def fetch_json(url: str, retries: int = 4) -> dict | None:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if attempt < retries - 1:
                time.sleep(0.5 * (attempt + 1))
        except Exception:
            if attempt < retries - 1:
                time.sleep(0.5 * (attempt + 1))
    return None


def extract_categories(cats: list) -> dict:
    out = {}
    for c in cats or []:
        cname = c.get("name", "")
        for s in c.get("stats", []):
            key = f"{cname}.{s.get('name', '')}"
            if key in KEEP_STATS and s.get("value") is not None:
                out[key] = s["value"]
    return out


def fetch_team_stats(season: int, team_id: str) -> tuple[str, dict | None]:
    key = f"{season}:{team_id}"
    url = f"{SITE}/teams/{team_id}/statistics?season={season}"
    d = fetch_json(url)
    if not d:
        return key, None
    res = d.get("results", {})
    own = extract_categories(res.get("stats", {}).get("categories", []))
    opp = extract_categories(res.get("opponent", []))
    req_s = d.get("requestedSeason") or {}
    return key, {
        "season": season,
        "teamId": team_id,
        "seasonType": req_s.get("type"),
        "own": own,
        "opp": opp,
    }


def parse_boxscore_team(t: dict) -> dict:
    sm = {s["name"]: s.get("displayValue") for s in t.get("statistics", [])}
    pass_att = None
    ca = sm.get("completionAttempts")
    if ca and "/" in ca:
        parts = ca.split("/")
        if len(parts) == 2 and parts[1].isdigit():
            pass_att = int(parts[1])
    elif ca and "-" in ca:
        parts = ca.split("-")
        if len(parts) == 2 and parts[1].isdigit():
            pass_att = int(parts[1])

    def to_int(val):
        try:
            return int(val)
        except (TypeError, ValueError):
            return None

    rush_att = to_int(sm.get("rushingAttempts"))
    plays = (pass_att + rush_att) if (pass_att is not None and rush_att is not None) else None
    return {
        "teamId": str(t["team"]["id"]),
        "abbr": t["team"].get("abbreviation"),
        "totalYards": to_int(sm.get("totalYards")),
        "netPassingYards": to_int(sm.get("netPassingYards")),
        "rushingYards": to_int(sm.get("rushingYards")),
        "passAtt": pass_att,
        "rushAtt": rush_att,
        "plays": plays,
        "turnovers": to_int(sm.get("turnovers")),
        "interceptions": to_int(sm.get("interceptions")),
        "fumblesLost": to_int(sm.get("fumblesLost")),
    }


def fetch_boxscore(event_id: str) -> tuple[str, dict | None]:
    url = f"{SITE}/summary?event={event_id}"
    d = fetch_json(url)
    if not d:
        return event_id, None
    teams = d.get("boxscore", {}).get("teams", [])
    if len(teams) != 2:
        return event_id, None
    parsed = [parse_boxscore_team(t) for t in teams]
    return event_id, {p["teamId"]: p for p in parsed}


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    history = json.loads((ROOT / "src/data/history.json").read_text())

    # 1. Collect unique (season, team_id) pairs + 2026 bracket teams
    pairs = sorted({(g["season"], str(g[side]["id"])) for g in history for side in ("home", "away")})
    for tid in CURRENT_TEAM_IDS:
        pairs.append((2026, tid))

    existing_team = json.loads(TEAM_STATS_PATH.read_text()) if TEAM_STATS_PATH.exists() else {}
    todo_pairs = [p for p in pairs if f"{p[0]}:{p[1]}" not in existing_team]
    print(f"Team-seasons total={len(pairs)}, cached={len(existing_team)}, fetching={len(todo_pairs)}")

    if todo_pairs:
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
            futs = [ex.submit(fetch_team_stats, s, tid) for s, tid in todo_pairs]
            done = 0
            for f in concurrent.futures.as_completed(futs):
                k, val = f.result()
                existing_team[k] = val
                done += 1
                if done % 100 == 0 or done == len(todo_pairs):
                    print(f"  team stats: {done}/{len(todo_pairs)}")
        TEAM_STATS_PATH.write_text(json.dumps(existing_team, sort_keys=True, indent=1))

    # 2. Collect bowl boxscores for all 487 games
    event_ids = [str(g["id"]) for g in history]
    existing_box = json.loads(BOXSCORES_PATH.read_text()) if BOXSCORES_PATH.exists() else {}
    todo_events = [eid for eid in event_ids if eid not in existing_box]
    print(f"Bowl events total={len(event_ids)}, cached={len(existing_box)}, fetching={len(todo_events)}")

    if todo_events:
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
            futs = [ex.submit(fetch_boxscore, eid) for eid in todo_events]
            done = 0
            for f in concurrent.futures.as_completed(futs):
                k, val = f.result()
                existing_box[k] = val
                done += 1
                if done % 100 == 0 or done == len(todo_events):
                    print(f"  boxscores: {done}/{len(todo_events)}")
        BOXSCORES_PATH.write_text(json.dumps(existing_box, sort_keys=True, indent=1))

    # Summary stats
    opp_ok = sum(1 for k, v in existing_team.items() if v and v.get("opp"))
    box_ok = sum(1 for k, v in existing_box.items() if v)
    print(f"Done. Team stats with opp data: {opp_ok}/{len(existing_team)}. Boxscores ok: {box_ok}/{len(existing_box)}.")


if __name__ == "__main__":
    main()
