#!/usr/bin/env python3
"""Build research/coach-pedigree/current.json for the 12 teams in the 2026-27 CFP bracket."""
import json
from pathlib import Path

LENS_DIR = Path(__file__).resolve().parent
DATA_DIR = LENS_DIR / "data"

PRIOR_ALPHA = 3.0

# 2026-27 CFP bracket teams (from src/lib/bracket.ts) and verified Dec 2026 head coaches
# (cross-checked against ESPN 2026 team coaches API and Wikipedia 2026 team season pages).
BRACKET_TEAMS = [
    {"id": "61", "seed": 1, "name": "Georgia", "abbr": "UGA", "coach": "Kirby Smart", "interim": False},
    {"id": "254", "seed": 2, "name": "Utah", "abbr": "UTAH", "coach": "Morgan Scalley", "interim": False},
    {"id": "87", "seed": 3, "name": "Notre Dame", "abbr": "ND", "coach": "Marcus Freeman", "interim": False},
    {"id": "154", "seed": 4, "name": "Wake Forest", "abbr": "WAKE", "coach": "Justin Kramer", "interim": True},
    {"id": "251", "seed": 5, "name": "Texas", "abbr": "TEX", "coach": "Steve Sarkisian", "interim": False},
    {"id": "2633", "seed": 6, "name": "Tennessee", "abbr": "TENN", "coach": "Josh Heupel", "interim": False},
    {"id": "2390", "seed": 7, "name": "Miami", "abbr": "MIA", "coach": "Mario Cristobal", "interim": False},
    {"id": "252", "seed": 8, "name": "BYU", "abbr": "BYU", "coach": "Kalani Sitake", "interim": False},
    {"id": "84", "seed": 9, "name": "Indiana", "abbr": "IU", "coach": "Curt Cignetti", "interim": False},
    {"id": "2641", "seed": 10, "name": "Texas Tech", "abbr": "TTU", "coach": "Joey McGuire", "interim": False},
    {"id": "2294", "seed": 11, "name": "Iowa", "abbr": "IOWA", "coach": "Kirk Ferentz", "interim": False},
    {"id": "68", "seed": 12, "name": "Boise State", "abbr": "BSU", "coach": "Spencer Danielson", "interim": False},
]

R1_SLOTS = [
    {"slot": "R1A", "home": "252", "away": "84", "label": "BYU vs Indiana"},
    {"slot": "R1B", "home": "2633", "away": "2294", "label": "Tennessee vs Iowa"},
    {"slot": "R1C", "home": "251", "away": "68", "label": "Texas vs Boise State"},
    {"slot": "R1D", "home": "2390", "away": "2641", "label": "Miami vs Texas Tech"},
]


def eb_win_rate(w, l, t=0):
    return (w + 0.5 * t + PRIOR_ALPHA) / (w + l + t + 2.0 * PRIOR_ALPHA)


def main():
    coach_histories = json.loads((DATA_DIR / "coach_histories.json").read_text())

    teams_out = {}
    for tm in BRACKET_TEAMS:
        b = coach_histories.get(tm["coach"], {})
        w = l = t = 0
        for s_str, entries in b.items():
            if int(s_str) <= 2025:
                for e in entries:
                    if e["outcome"] == "W":
                        w += 1
                    elif e["outcome"] == "L":
                        l += 1
                    elif e["outcome"] == "T":
                        t += 1
        p_hat = round(eb_win_rate(w, l, t), 6)
        teams_out[tm["id"]] = {
            "seed": tm["seed"],
            "name": tm["name"],
            "abbr": tm["abbr"],
            "coach": tm["coach"],
            "interim": tm["interim"],
            "bowl_wins": w,
            "bowl_losses": l,
            "bowl_ties": t,
            "bowl_games": w + l + t,
            "eb_bowl_win_rate": p_hat,
        }

    r1_out = []
    for s in R1_SLOTS:
        ht = teams_out[s["home"]]
        at = teams_out[s["away"]]
        x = round(ht["eb_bowl_win_rate"] - at["eb_bowl_win_rate"], 6)
        if x > 0:
            favored = ht["name"]
        elif x < 0:
            favored = at["name"]
        else:
            favored = "Even"
        r1_out.append(
            {
                "slot": s["slot"],
                "matchup": s["label"],
                "home_id": s["home"],
                "home": ht["name"],
                "home_coach": ht["coach"],
                "home_record": f"{ht['bowl_wins']}-{ht['bowl_losses']}",
                "away_id": s["away"],
                "away": at["name"],
                "away_coach": at["coach"],
                "away_record": f"{at['bowl_wins']}-{at['bowl_losses']}",
                "x": x,
                "favors": favored,
            }
        )

    out = {
        "season": "2026-27",
        "as_of": "2026-12-17",
        "feature": "eb_bowl_win_rate_diff (Beta(3,3) prior; positive favors home team)",
        "teams": teams_out,
        "first_round": r1_out,
    }
    out_path = LENS_DIR / "current.json"
    out_path.write_text(json.dumps(out, indent=2) + "\n")
    print(json.dumps(out["first_round"], indent=2))


if __name__ == "__main__":
    main()
