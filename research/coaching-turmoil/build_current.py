#!/usr/bin/env python3
"""Compute the coaching-turmoil feature for all 12 teams in the 2026-27 CFP
bracket and the four first-round games, writing research/coaching-turmoil/current.json.
"""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from build_features import (
    build_fbs_name_map,
    classify_hc_turmoil,
    extract_poached_coordinators,
    norm,
)

DATA = ROOT / "data"
REPO = ROOT.parent.parent

# From src/lib/bracket.ts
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

FIRST_ROUND = [
    {"slot": "R1A", "espnId": "401874295", "kickoff": "2026-12-19T01:00:00Z", "home": "252", "away": "84"},
    {"slot": "R1B", "espnId": "401874296", "kickoff": "2026-12-19T17:00:00Z", "home": "2633", "away": "2294"},
    {"slot": "R1C", "espnId": "401874297", "kickoff": "2026-12-19T20:30:00Z", "home": "251", "away": "68"},
    {"slot": "R1D", "espnId": "401874298", "kickoff": "2026-12-20T00:30:00Z", "home": "2390", "away": "2641"},
]

# Quarterfinal bye teams' first game dates
FIRST_GAME_DATE = {
    "252": "2026-12-19",
    "84": "2026-12-19",
    "2633": "2026-12-19",
    "2294": "2026-12-19",
    "251": "2026-12-19",
    "68": "2026-12-19",
    "2390": "2026-12-20",
    "2641": "2026-12-20",
    "254": "2026-12-31",
    "87": "2027-01-01",
    "61": "2027-01-01",
    "154": "2027-01-02",
}


def main():
    history = json.loads((REPO / "src/data/history.json").read_text())
    recs = json.loads((DATA / "wiki_coaching_changes.json").read_text())
    cinfo = json.loads((DATA / "coach_infoboxes_2014_2020.json").read_text())
    fbs_map = build_fbs_name_map(history)

    hc_by_st: dict[tuple[int, str], list[dict]] = {}
    for r in recs:
        if r["season"] == 2026:
            hc_by_st.setdefault((2026, norm(r["school"])), []).append(r)

    coord_by_st = extract_poached_coordinators(recs, cinfo, fbs_map, max_season=2026)

    teams_out = {}
    for t in BRACKET_TEAMS:
        tid = t["id"]
        sn = norm(t["name"])
        gdate = FIRST_GAME_DATE[tid]
        hc_score, hc_label, hc_ev = classify_hc_turmoil(
            2026, sn, gdate, hc_by_st.get((2026, sn), []), {}
        )
        c_evs = [c for c in coord_by_st.get((2026, sn), []) if c["date"] < gdate]
        seen_c = set()
        c_unique = []
        for c in c_evs:
            if c["coach"] not in seen_c:
                seen_c.add(c["coach"])
                c_unique.append(c)
        coord_score = float(len(c_unique))
        total = hc_score + coord_score

        events = []
        for e in hc_ev:
            events.append(
                f"HC {e['outgoing_coach']} ({e['reason']}, {e['date']}) -> {e['replacement']}"
            )
        for c in c_unique:
            events.append(
                f"Coordinator {c['coach']} ({c['role']}) hired as HC by {c['hired_by']} ({c['date']})"
            )

        teams_out[tid] = {
            "id": tid,
            "seed": t["seed"],
            "name": t["name"],
            "abbr": t["abbr"],
            "turmoil_score": total,
            "hc_score": hc_score,
            "hc_label": hc_label,
            "coord_score": coord_score,
            "events": events,
        }

    first_round_out = []
    for m in FIRST_ROUND:
        home = teams_out[m["home"]]
        away = teams_out[m["away"]]
        x = away["turmoil_score"] - home["turmoil_score"]
        if x > 0:
            favors = home["name"]
            favors_id = home["id"]
        elif x < 0:
            favors = away["name"]
            favors_id = away["id"]
        else:
            favors = "even"
            favors_id = None
        first_round_out.append(
            {
                "slot": m["slot"],
                "espnId": m["espnId"],
                "kickoff": m["kickoff"],
                "home": {"id": home["id"], "name": home["name"], "turmoil_score": home["turmoil_score"]},
                "away": {"id": away["id"], "name": away["name"], "turmoil_score": away["turmoil_score"]},
                "x": x,
                "favors": favors,
                "favors_id": favors_id,
            }
        )

    out = {
        "as_of": "2026-12-17",
        "season": 2026,
        "feature_sign": "x = turmoil(away) - turmoil(home); positive favors home team",
        "teams": teams_out,
        "first_round": first_round_out,
        "quarterfinal_notes": {
            "PEACH": "No. 1 Georgia has turmoil_score=1.0 (DC Glenn Schumann hired by Florida State on Nov 23, 2026); lens favors the BYU/Indiana winner (0.0) by x=-1.0.",
            "ROSE": "No. 4 Wake Forest has turmoil_score=2.0 (HC Jake Dickert hired by Michigan on Dec 11, 2026; interim HC Justin Kramer); lens favors the Texas/Boise State winner (0.0) by x=-2.0.",
            "COTTON": "No. 3 Notre Dame (0.0) vs Tennessee/Iowa winner (0.0); even (x=0.0).",
            "FIESTA": "No. 2 Utah (0.0) vs Miami (1.0) / Texas Tech (0.0); favors Utah if Miami advances (x=+1.0), even if Texas Tech advances (x=0.0).",
        },
    }
    out_path = ROOT / "current.json"
    out_path.write_text(json.dumps(out, indent=2) + "\n")
    print(f"Wrote {out_path}")
    for r in first_round_out:
        print(f"  {r['slot']}: {r['home']['name']} ({r['home']['turmoil_score']}) vs {r['away']['name']} ({r['away']['turmoil_score']}) -> x={r['x']:+.1f}, favors={r['favors']}")


if __name__ == "__main__":
    main()
