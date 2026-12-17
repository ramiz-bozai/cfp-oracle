#!/usr/bin/env python3
"""Compute the QB Experience feature for all 12 teams in the 2026-27 CFP bracket
and the 4 first-round matchups, writing research/qb-experience/current.json.
"""
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
sys.path.insert(0, str(HERE))
import collect  # noqa: E402
import build_feature  # noqa: E402

# From src/lib/bracket.ts
TEAMS = [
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
    {"slot": "R1A", "espnId": "401874295", "kickoff": "2026-12-19T01:00:00Z", "home": "252", "away": "84"},
    {"slot": "R1B", "espnId": "401874296", "kickoff": "2026-12-19T17:00:00Z", "home": "2633", "away": "2294"},
    {"slot": "R1C", "espnId": "401874297", "kickoff": "2026-12-19T20:30:00Z", "home": "251", "away": "68"},
    {"slot": "R1D", "espnId": "401874298", "kickoff": "2026-12-20T00:30:00Z", "home": "2390", "away": "2641"},
]

CUTOFF_DATE = "2026-12-18T00:00:00Z"


def get_team_current_qb(team):
    tid = team["id"]
    sched_url = f"https://site.api.espn.com/apis/site/v2/sports/football/college-football/teams/{tid}/schedule?season=2026&seasontype=2"
    sched = collect.fetch_json(sched_url)
    evs = sched.get("events", []) if sched else []
    completed = [
        e for e in evs
        if e.get("competitions", [{}])[0].get("status", {}).get("type", {}).get("completed")
    ]
    if not completed:
        return None
    last_ev = completed[-1]
    last_eid = str(last_ev["id"])
    last_date = last_ev.get("date", "")
    summary = collect.fetch_json(
        f"https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event={last_eid}"
    )
    qb = collect.extract_team_qb(summary, tid) if summary else None

    # Also check season passing leader from team statistics/leaders if available
    season_leader = None
    if summary:
        for tl in summary.get("leaders", []):
            if str(tl.get("team", {}).get("id")) == tid:
                for cat in tl.get("leaders", []):
                    if cat.get("name") == "passingYards" and cat.get("leaders"):
                        l0 = cat["leaders"][0]
                        season_leader = {
                            "id": str(l0["athlete"]["id"]),
                            "name": l0["athlete"]["displayName"],
                            "displayValue": l0.get("displayValue", ""),
                        }

    return {
        "team": team,
        "last_game_id": last_eid,
        "last_game_date": last_date,
        "last_game_name": last_ev.get("shortName", ""),
        "qb": qb,
        "season_passing_leader": season_leader,
    }


def main():
    team_records = {}
    gamelogs = {}

    for t in TEAMS:
        rec = get_team_current_qb(t)
        qb = rec["qb"] if rec else None
        if not qb:
            print(f"WARNING: could not find QB for {t['name']} ({t['id']})")
            continue
        aid = qb["id"]
        gl = collect.fetch_athlete_gamelogs(aid, 2026)
        gamelogs[aid] = gl
        exp = build_feature.compute_qb_exp(aid, "CURRENT_CFP", CUTOFF_DATE, gamelogs)
        team_records[t["id"]] = {
            "id": t["id"],
            "seed": t["seed"],
            "name": t["name"],
            "abbr": t["abbr"],
            "qb_id": aid,
            "qb_name": qb["name"],
            "last_game": f"{rec['last_game_name']} ({rec['last_game_date'][:10]})",
            "season_leader_matches": (
                rec["season_passing_leader"]["id"] == aid
                if rec["season_passing_leader"] else None
            ),
            "season_passing_leader": rec["season_passing_leader"],
            "career_starts": exp["starts"],
            "log1p_starts": round(math.log1p(exp["starts"]), 4),
            "career_gp": exp["gp"],
            "career_att": exp["att"],
            "career_seasons": exp["seasons"],
        }
        print(
            f"#{t['seed']:2d} {t['name']:12s} | QB: {qb['name']:20s} ({aid}) "
            f"| starts={exp['starts']:2d} | log1p={math.log1p(exp['starts']):.4f} "
            f"| gp={exp['gp']:2d} | att={exp['att']:4d} | seasons={exp['seasons']} "
            f"| leader_match={team_records[t['id']]['season_leader_matches']}"
        )

    (DATA_DIR / "current_qbs.json").write_text(json.dumps({"teams": team_records, "gamelogs": gamelogs}, indent=2) + "\n")

    first_round = []
    print("\nFirst-Round Matchups (positive x favors HOME team):")
    for m in R1_MATCHUPS:
        h = team_records[m["home"]]
        a = team_records[m["away"]]
        x = math.log1p(h["career_starts"]) - math.log1p(a["career_starts"])
        favored = h["name"] if x > 0 else (a["name"] if x < 0 else "Even")
        favored_id = h["id"] if x > 0 else (a["id"] if x < 0 else None)
        entry = {
            "slot": m["slot"],
            "espnId": m["espnId"],
            "kickoff": m["kickoff"],
            "home_id": h["id"],
            "home_name": h["name"],
            "home_qb": h["qb_name"],
            "home_starts": h["career_starts"],
            "away_id": a["id"],
            "away_name": a["name"],
            "away_qb": a["qb_name"],
            "away_starts": a["career_starts"],
            "x": round(x, 4),
            "favors": favored,
            "favors_id": favored_id,
        }
        first_round.append(entry)
        print(
            f"  {m['slot']}: {h['name']} ({h['qb_name']}, {h['career_starts']} starts) vs "
            f"{a['name']} ({a['qb_name']}, {a['career_starts']} starts) -> x={x:+.4f}, favors {favored}"
        )

    out = {
        "lens": "qb-experience",
        "as_of": CUTOFF_DATE,
        "feature_definition": "x = log(1 + home_career_starts) - log(1 + away_career_starts), where career_starts is prior games with passingAttempts >= 10 or (passingAttempts + rushingAttempts) >= 15",
        "teams": team_records,
        "first_round": first_round,
    }
    (HERE / "current.json").write_text(json.dumps(out, indent=2) + "\n")
    print(f"\nWrote {HERE / 'current.json'}")


if __name__ == "__main__":
    main()
