#!/usr/bin/env python3
"""Build feature.csv and current.json for the Recruiting Talent lens.

Pre-registered primary feature:
  x = home_pts4 - away_pts4
where pts4(team, S) is the mean 247Sports Composite Team Recruiting Ranking points
across the 4 recruiting classes [S-3, S-2, S-1, S] (the four scholarship cohorts on
the roster in season S; all signed by Feb S, ~10 months before Dec/Jan bowl games).
If a team has 3 of 4 classes (e.g. UAB's 2015 hiatus or an FCS-to-FBS transition),
the mean of the 3 available classes is used; if fewer than 3 are present, x is blank.
Positive x favors the HOME team.
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
LENS_DIR = Path(__file__).resolve().parent
DATA_DIR = LENS_DIR / "data"

ALIASES = {
    "App State": "Appalachian State",
    "Florida International": "FIU",
    "Florida Intl": "FIU",
    "Hawai'i": "Hawaii",
    "San José State": "San Jose State",
    "Connecticut": "UConn",
    "Southern Mississippi": "Southern Miss",
    "UT San Antonio": "UTSA",
}

# 2026-27 CFP bracket teams from src/lib/bracket.ts
BRACKET_TEAMS = [
    ("61", 1, "Georgia", "UGA"),
    ("254", 2, "Utah", "UTAH"),
    ("87", 3, "Notre Dame", "ND"),
    ("154", 4, "Wake Forest", "WAKE"),
    ("251", 5, "Texas", "TEX"),
    ("2633", 6, "Tennessee", "TENN"),
    ("2390", 7, "Miami", "MIA"),
    ("252", 8, "BYU", "BYU"),
    ("84", 9, "Indiana", "IU"),
    ("2641", 10, "Texas Tech", "TTU"),
    ("2294", 11, "Iowa", "IOWA"),
    ("68", 12, "Boise State", "BSU"),
]

# First-round matchups from src/lib/bracket.ts (campusHost is home)
FIRST_ROUND = [
    {"slot": "R1A", "espnId": "401874295", "home_id": "252", "away_id": "84"},    # BYU vs Indiana
    {"slot": "R1B", "espnId": "401874296", "home_id": "2633", "away_id": "2294"}, # Tennessee vs Iowa
    {"slot": "R1C", "espnId": "401874297", "home_id": "251", "away_id": "68"},    # Texas vs Boise State
    {"slot": "R1D", "espnId": "401874298", "home_id": "2390", "away_id": "2641"}, # Miami vs Texas Tech
]


def load_recruiting():
    by_year = {}
    for yr in range(2011, 2027):
        p = DATA_DIR / f"247_composite_{yr}.json"
        rows = json.loads(p.read_text())
        by_year[yr] = {r["team"]: r for r in rows}
    return by_year


def team_metrics(by_year, name, season, min_classes=3):
    mapped = ALIASES.get(name, name)
    rows = [by_year[y].get(mapped) for y in range(season - 3, season + 1)]
    valid = [r for r in rows if r is not None and r["points"] is not None]
    if len(valid) < min_classes:
        return None
    pts = sum(r["points"] for r in valid) / len(valid)
    avg_rating = sum(r["avg_rating"] for r in valid if r["avg_rating"] is not None) / len(valid)
    rank = sum(r["rank"] for r in valid) / len(valid)
    total_commits = sum(r["commits"] for r in valid)
    total_bc = sum(r["stars_5"] + r["stars_4"] for r in valid)
    bcr = total_bc / total_commits if total_commits > 0 else 0.0
    return {
        "n_classes": len(valid),
        "pts4": round(pts, 4),
        "avg_rating4": round(avg_rating, 4),
        "rank4": round(rank, 2),
        "blue_chip_ratio4": round(bcr, 4),
        "blue_chips_4yr": total_bc,
        "commits_4yr": total_commits,
        "classes": {
            str(r["year"]): {
                "rank": r["rank"],
                "points": r["points"],
                "avg_rating": r["avg_rating"],
                "commits": r["commits"],
                "stars_5": r["stars_5"],
                "stars_4": r["stars_4"],
                "stars_3": r["stars_3"],
            }
            for r in valid
        },
    }


def main():
    by_year = load_recruiting()
    games = json.loads((ROOT / "src/data/history.json").read_text())

    out_csv = LENS_DIR / "feature.csv"
    with open(out_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "x"])
        covered = 0
        for g in games:
            hm = team_metrics(by_year, g["home"]["name"], g["season"], min_classes=3)
            am = team_metrics(by_year, g["away"]["name"], g["season"], min_classes=3)
            if hm is not None and am is not None:
                x = round(hm["pts4"] - am["pts4"], 4)
                w.writerow([g["id"], x])
                covered += 1
            else:
                w.writerow([g["id"], ""])
    print(f"Wrote {out_csv} ({covered}/{len(games)} games covered)")

    # Build current.json for 2026-27 bracket (season 2026 -> classes 2023-2026)
    teams_out = {}
    id_to_name = {}
    for tid, seed, name, abbr in BRACKET_TEAMS:
        id_to_name[tid] = name
        m = team_metrics(by_year, name, 2026, min_classes=4)
        teams_out[tid] = {
            "id": tid,
            "seed": seed,
            "name": name,
            "abbr": abbr,
            **m,
        }

    r1_out = []
    for m in FIRST_ROUND:
        h = teams_out[m["home_id"]]
        a = teams_out[m["away_id"]]
        x = round(h["pts4"] - a["pts4"], 4)
        favored = h["name"] if x > 0 else (a["name"] if x < 0 else "Even")
        r1_out.append({
            "slot": m["slot"],
            "espnId": m["espnId"],
            "matchup": f"{h['name']} vs {a['name']}",
            "home": h["name"],
            "away": a["name"],
            "home_id": h["id"],
            "away_id": a["id"],
            "home_pts4": h["pts4"],
            "away_pts4": a["pts4"],
            "x": x,
            "favored": favored,
            "favored_id": h["id"] if x > 0 else (a["id"] if x < 0 else None),
            "home_blue_chip_ratio4": h["blue_chip_ratio4"],
            "away_blue_chip_ratio4": a["blue_chip_ratio4"],
        })

    current = {
        "season": 2026,
        "classes_used": [2023, 2024, 2025, 2026],
        "feature": "home_pts4 - away_pts4 (4-year average 247Sports Composite Team Recruiting Ranking points; positive favors home)",
        "teams": teams_out,
        "first_round": r1_out,
    }
    out_cur = LENS_DIR / "current.json"
    out_cur.write_text(json.dumps(current, indent=2) + "\n")
    print(f"Wrote {out_cur}")


if __name__ == "__main__":
    main()
