#!/usr/bin/env python3
"""Fetch and cache ESPN historical college football standings (conference memberships) for 2014-2026."""
import gzip
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def fetch_season_standings(season: int) -> dict:
    out_path = DATA_DIR / f"standings_{season}.json.gz"
    if out_path.exists():
        with gzip.open(out_path, "rt", encoding="utf-8") as f:
            return json.load(f)
    url = f"https://site.api.espn.com/apis/v2/sports/football/college-football/standings?season={season}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    with gzip.open(out_path, "wt", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
    time.sleep(0.15)
    return data


def extract_memberships(standings_data: dict) -> dict[str, dict]:
    """Return {team_id: {conf_id, conf_name, team_name}}."""
    memberships = {}
    for conf in standings_data.get("children", []):
        conf_id = str(conf.get("id", ""))
        conf_name = conf.get("shortName") or conf.get("name") or ""

        def walk(node):
            for entry in node.get("standings", {}).get("entries", []):
                team = entry.get("team", {})
                tid = str(team.get("id", ""))
                if tid:
                    memberships[tid] = {
                        "conf_id": conf_id,
                        "conf_name": conf_name,
                        "team_name": team.get("displayName", ""),
                        "abbr": team.get("abbreviation", ""),
                    }
            for child in node.get("children", []):
                walk(child)

        walk(conf)
    return memberships


def main():
    all_memberships = {}
    for season in range(2014, 2027):
        raw = fetch_season_standings(season)
        mem = extract_memberships(raw)
        all_memberships[str(season)] = mem
        print(f"Season {season}: {len(mem)} FBS teams mapped")

    (DATA_DIR / "conferences_by_season.json").write_text(
        json.dumps(all_memberships, indent=2, sort_keys=True) + "\n"
    )

    # Verify coverage against history.json
    history = json.loads((ROOT / "src/data/history.json").read_text())
    missing = []
    for g in history:
        s = str(g["season"])
        mem = all_memberships.get(s, {})
        for side in ("home", "away"):
            t = g[side]
            if str(t["id"]) not in mem:
                missing.append((g["season"], g["id"], g["label"], side, t["id"], t["name"]))

    print(f"\nHistory games: {len(history)}")
    print(f"Missing team-season mappings: {len(missing)}")
    for row in missing[:30]:
        print("  MISSING:", row)


if __name__ == "__main__":
    main()
