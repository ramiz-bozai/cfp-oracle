#!/usr/bin/env python3
"""Build research/special-teams/feature.csv and research/special-teams/current.json.

Pre-registered primary feature (st_composite):
Equal-weighted 3-pillar Special Teams differential (home - away):
  1/3 Kicking   : Bayesian-shrunk FG%  = (FGM + 5*0.75) / (FGA + 5), scale = 0.08
  1/3 Punting   : netAvgPuntYards,                                    scale = 2.65
  1/3 Returning : 1/2 shrunk KR avg + 1/2 shrunk PR avg
                  KR = (krYds + 5*21.0) / (krAtt + 5),                scale = 2.50
                  PR = (prYds + 5*9.0)  / (prAtt + 5),                scale = 3.00

Positive x favors the HOME team.
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DIR = Path(__file__).resolve().parent
CACHE_FILE = DIR / "data" / "espn_stats.json"
FEATURE_CSV = DIR / "feature.csv"
CURRENT_JSON = DIR / "current.json"

# Fixed domain constants (FBS regular-season priors and dispersion scales)
FG_PRIOR, FG_K, FG_SD = 0.75, 5.0, 0.08
NP_MEAN, NP_SD = 39.0, 2.65
KR_PRIOR, KR_K, KR_SD = 21.0, 5.0, 2.50
PR_PRIOR, PR_K, PR_SD = 9.0, 5.0, 3.00

# 2026-27 CFP bracket teams and First-Round matchups (from src/lib/bracket.ts)
BRACKET_TEAMS = [
    {"id": "61", "seed": 1, "name": "Georgia", "abbr": "UGA"},
    {"id": "254", "seed": 2, "name": "Utah", "abbr": "UTAH"},
    {"id": "87", "seed": 3, "name": "Notre Dame", "abbr": "ND"},
    {"id": "154", "seed": 4, "name": "Wake Forest", "abbr": "WAKE"},
    {"id": "251", "seed": 5, "name": "Texas", "abbr": "TEX"},
    {"id": "2633", "seed": 6, "name": "Tennessee", "abbr": "TENN"},
    {"id": "2390", "seed": 7, "name": "Miami", "abbr": "MIA"},
    {"id": "252", "seed": 8, "name": "BYU", "abbr": "BYU"},
    {"id": "84", "seed": 9, "name": "Indiana", "abbr": "IU"},
    {"id": "2641", "seed": 10, "name": "Texas Tech", "abbr": "TTU"},
    {"id": "2294", "seed": 11, "name": "Iowa", "abbr": "IOWA"},
    {"id": "68", "seed": 12, "name": "Boise State", "abbr": "BSU"},
]

R1_MATCHUPS = [
    {"slot": "R1A", "espnId": "401874295", "home": "252", "away": "84", "venue": "LaVell Edwards Stadium, Provo, UT"},
    {"slot": "R1B", "espnId": "401874296", "home": "2633", "away": "2294", "venue": "Neyland Stadium, Knoxville, TN"},
    {"slot": "R1C", "espnId": "401874297", "home": "251", "away": "68", "venue": "DKR-Texas Memorial Stadium, Austin, TX"},
    {"slot": "R1D", "espnId": "401874298", "home": "2390", "away": "2641", "venue": "Hard Rock Stadium, Miami Gardens, FL"},
]


def team_components(rec: dict) -> dict | None:
    if not rec:
        return None
    k = rec.get("kicking", {})
    p = rec.get("punting", {})
    r = rec.get("returning", {})

    fgm = k.get("fieldGoalsMade")
    fga = k.get("fieldGoalAttempts")
    net_punt = p.get("netAvgPuntYards")
    kr_att = r.get("kickReturns")
    kr_yds = r.get("kickReturnYards")
    pr_att = r.get("puntReturns")
    pr_yds = r.get("puntReturnYards")

    if any(v is None for v in (fgm, fga, net_punt, kr_att, kr_yds, pr_att, pr_yds)):
        return None

    fg_shrunk = (fgm + FG_K * FG_PRIOR) / (fga + FG_K)
    kr_shrunk = (kr_yds + KR_K * KR_PRIOR) / (kr_att + KR_K)
    pr_shrunk = (pr_yds + PR_K * PR_PRIOR) / (pr_att + PR_K)

    z_fg = (fg_shrunk - FG_PRIOR) / FG_SD
    z_np = (net_punt - NP_MEAN) / NP_SD
    z_kr = (kr_shrunk - KR_PRIOR) / KR_SD
    z_pr = (pr_shrunk - PR_PRIOR) / PR_SD
    z_ret = 0.5 * z_kr + 0.5 * z_pr

    st_rating = (z_fg + z_np + z_ret) / 3.0

    return {
        "st_rating": round(st_rating, 4),
        "fg_made": int(fgm),
        "fg_att": int(fga),
        "fg_pct": round(k.get("fieldGoalPct", 0.0), 2),
        "fg_shrunk_pct": round(fg_shrunk * 100.0, 2),
        "net_punt_avg": round(net_punt, 2),
        "gross_punt_avg": round(p.get("grossAvgPuntYards", net_punt), 2),
        "kr_att": int(kr_att),
        "kr_avg": round(r.get("yardsPerKickReturn", 0.0), 2),
        "kr_shrunk": round(kr_shrunk, 2),
        "pr_att": int(pr_att),
        "pr_avg": round(r.get("yardsPerPuntReturn", 0.0), 2),
        "pr_shrunk": round(pr_shrunk, 2),
        "z_fg": round(z_fg, 4),
        "z_np": round(z_np, 4),
        "z_ret": round(z_ret, 4),
    }


def main():
    stats = json.loads(CACHE_FILE.read_text())
    hist = json.loads((ROOT / "src/data/history.json").read_text())

    rows = []
    missing = 0
    for g in hist:
        s = g["season"]
        h = team_components(stats.get(f"{s}:{g['home']['id']}"))
        a = team_components(stats.get(f"{s}:{g['away']['id']}"))
        if h is None or a is None:
            rows.append((g["id"], ""))
            missing += 1
        else:
            x = h["st_rating"] - a["st_rating"]
            rows.append((g["id"], f"{x:.6f}"))

    with open(FEATURE_CSV, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "x"])
        w.writerows(rows)

    print(f"Wrote {len(rows)} rows to {FEATURE_CSV} (missing={missing})")

    # Build current.json for 2026-27 bracket
    team_by_id = {t["id"]: t for t in BRACKET_TEAMS}
    teams_out = {}
    for t in BRACKET_TEAMS:
        comp = team_components(stats.get(f"2026:{t['id']}"))
        teams_out[t["id"]] = {
            "id": t["id"],
            "seed": t["seed"],
            "name": t["name"],
            "abbr": t["abbr"],
            **comp,
        }

    r1_out = []
    for m in R1_MATCHUPS:
        h = teams_out[m["home"]]
        a = teams_out[m["away"]]
        x = round(h["st_rating"] - a["st_rating"], 4)
        favored = h["name"] if x > 0 else (a["name"] if x < 0 else "Even")
        r1_out.append({
            "slot": m["slot"],
            "espnId": m["espnId"],
            "matchup": f"{a['name']} at {h['name']}",
            "venue": m["venue"],
            "home": {"id": h["id"], "name": h["name"], "seed": h["seed"], "st_rating": h["st_rating"]},
            "away": {"id": a["id"], "name": a["name"], "seed": a["seed"], "st_rating": a["st_rating"]},
            "x_home_minus_away": x,
            "favored": favored,
            "edge_magnitude": round(abs(x), 4),
        })

    current = {
        "season": 2026,
        "feature": "st_composite",
        "description": (
            "Equal-weighted 3-pillar Special Teams rating (1/3 shrunk FG%, 1/3 net punting avg, "
            "1/3 combined shrunk kick+punt return avg). Positive x favors the home team."
        ),
        "note": (
            "In ESPN's 2026 types/2 feed, netAvgPuntYards equals grossAvgPuntYards because "
            "opponent punt return yards allowed are not populated; this season-level offset "
            "cancels out in the home-minus-away matchup differential x."
        ),
        "teams": teams_out,
        "first_round": r1_out,
    }
    CURRENT_JSON.write_text(json.dumps(current, indent=2) + "\n")
    print(f"Wrote {CURRENT_JSON}")


if __name__ == "__main__":
    main()
