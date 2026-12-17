#!/usr/bin/env python3
"""Build research/elevation/feature.csv and research/elevation/current.json from cached data.

Pre-registered primary specification:
  shock(team) = max(0, V - C_team)   [upward hypoxic elevation climb in feet]
  x = shock(away) - shock(home) = max(0, V - C_away) - max(0, V - C_home)

Positive x means the away team climbs more elevation than the home team, favoring HOME.
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
ELEV_DIR = Path(__file__).resolve().parent
DATA_DIR = ELEV_DIR / "data"

GAME_VENUE_FALLBACKS = {
    "401135269": {
        "id": "3610",
        "fullName": "Aloha Stadium",
        "address": {"city": "Honolulu", "state": "HI", "country": "USA"},
    }
}

# 2026-27 CFP Bracket from src/lib/bracket.ts (teams, venues, and first-round matchups)
BRACKET_TEAMS = [
    {"id": "61", "seed": 1, "name": "Georgia", "abbr": "UGA", "city": "Athens, GA", "bracketElevFt": 650},
    {"id": "254", "seed": 2, "name": "Utah", "abbr": "UTAH", "city": "Salt Lake City, UT", "bracketElevFt": 4650},
    {"id": "87", "seed": 3, "name": "Notre Dame", "abbr": "ND", "city": "South Bend, IN", "bracketElevFt": 720},
    {"id": "154", "seed": 4, "name": "Wake Forest", "abbr": "WAKE", "city": "Winston-Salem, NC", "bracketElevFt": 970},
    {"id": "251", "seed": 5, "name": "Texas", "abbr": "TEX", "city": "Austin, TX", "bracketElevFt": 500},
    {"id": "2633", "seed": 6, "name": "Tennessee", "abbr": "TENN", "city": "Knoxville, TN", "bracketElevFt": 890},
    {"id": "2390", "seed": 7, "name": "Miami", "abbr": "MIA", "city": "Coral Gables, FL", "bracketElevFt": 10},
    {"id": "252", "seed": 8, "name": "BYU", "abbr": "BYU", "city": "Provo, UT", "bracketElevFt": 4550},
    {"id": "84", "seed": 9, "name": "Indiana", "abbr": "IU", "city": "Bloomington, IN", "bracketElevFt": 770},
    {"id": "2641", "seed": 10, "name": "Texas Tech", "abbr": "TTU", "city": "Lubbock, TX", "bracketElevFt": 3250},
    {"id": "2294", "seed": 11, "name": "Iowa", "abbr": "IOWA", "city": "Iowa City, IA", "bracketElevFt": 690},
    {"id": "68", "seed": 12, "name": "Boise State", "abbr": "BSU", "city": "Boise, ID", "bracketElevFt": 2730},
]

FIRST_ROUND_SLOTS = [
    {
        "slotId": "R1A",
        "espnId": "401874295",
        "label": "First Round",
        "homeId": "252",
        "awayId": "84",
        "venue": "LaVell Edwards Stadium",
        "venueCity": "Provo, UT",
        "venueLocKey": "Provo|UT|USA",
        "bracketVenueElevFt": 4550,
    },
    {
        "slotId": "R1B",
        "espnId": "401874296",
        "label": "First Round",
        "homeId": "2633",
        "awayId": "2294",
        "venue": "Neyland Stadium",
        "venueCity": "Knoxville, TN",
        "venueLocKey": "Knoxville|TN|USA",
        "bracketVenueElevFt": 890,
    },
    {
        "slotId": "R1C",
        "espnId": "401874297",
        "label": "First Round",
        "homeId": "251",
        "awayId": "68",
        "venue": "DKR–Texas Memorial Stadium",
        "venueCity": "Austin, TX",
        "venueLocKey": "Austin|TX|USA",
        "bracketVenueElevFt": 500,
    },
    {
        "slotId": "R1D",
        "espnId": "401874298",
        "label": "First Round",
        "homeId": "2390",
        "awayId": "2641",
        "venue": "Hard Rock Stadium",
        "venueCity": "Miami Gardens, FL",
        "venueLocKey": "Miami Gardens|FL|USA",
        "bracketVenueElevFt": 10,
    },
]


def loc_key(addr):
    city = (addr.get("city") or "").strip()
    state = (addr.get("state") or "").strip()
    country = (addr.get("country") or "USA").strip()
    if country in ("US", ""):
        country = "USA"
    return f"{city}|{state}|{country}"


def upward_shock(venue_ft, campus_ft):
    return max(0.0, venue_ft - campus_ft)


def build_feature_csv(games, gv, tv, locs):
    out_csv = ELEV_DIR / "feature.csv"
    rows = []
    missing = 0
    for g in games:
        gid = g["id"]
        v = gv.get(gid) or GAME_VENUE_FALLBACKS.get(gid)
        ht = tv.get(str(g["home"]["id"]))
        at = tv.get(str(g["away"]["id"]))
        if not v or not ht or not at:
            rows.append((gid, ""))
            missing += 1
            continue
        v_elev = locs.get(loc_key(v["address"]), {}).get("elev_ft")
        h_elev = locs.get(loc_key(ht["address"]), {}).get("elev_ft")
        a_elev = locs.get(loc_key(at["address"]), {}).get("elev_ft")
        if v_elev is None or h_elev is None or a_elev is None:
            rows.append((gid, ""))
            missing += 1
            continue
        x = upward_shock(v_elev, a_elev) - upward_shock(v_elev, h_elev)
        rows.append((gid, f"{x:.1f}"))

    with open(out_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "x"])
        w.writerows(rows)
    print(f"Wrote {out_csv} ({len(rows) - missing}/{len(rows)} non-blank)")


def build_current_json(tv, locs):
    teams_out = {}
    for t in BRACKET_TEAMS:
        tid = t["id"]
        addr = tv[tid]["address"]
        elev_ft = locs[loc_key(addr)]["elev_ft"]
        teams_out[tid] = {
            "id": tid,
            "seed": t["seed"],
            "name": t["name"],
            "abbr": t["abbr"],
            "city": f"{addr.get('city')}, {addr.get('state')}",
            "campusElevFt": elev_ft,
            "bracketElevFt": t["bracketElevFt"],
        }

    first_round = []
    for s in FIRST_ROUND_SLOTS:
        home = teams_out[s["homeId"]]
        away = teams_out[s["awayId"]]
        v_elev = locs[s["venueLocKey"]]["elev_ft"]
        home_shock = round(upward_shock(v_elev, home["campusElevFt"]), 1)
        away_shock = round(upward_shock(v_elev, away["campusElevFt"]), 1)
        x = round(away_shock - home_shock, 1)
        if x > 0:
            favors = home["name"]
            favors_id = home["id"]
        elif x < 0:
            favors = away["name"]
            favors_id = away["id"]
        else:
            favors = "Even"
            favors_id = None
        first_round.append({
            "slotId": s["slotId"],
            "espnId": s["espnId"],
            "matchup": f"{home['name']} vs {away['name']}",
            "venue": s["venue"],
            "venueCity": s["venueCity"],
            "venueElevFt": v_elev,
            "home": {
                "id": home["id"],
                "name": home["name"],
                "abbr": home["abbr"],
                "campusElevFt": home["campusElevFt"],
                "upwardShockFt": home_shock,
            },
            "away": {
                "id": away["id"],
                "name": away["name"],
                "abbr": away["abbr"],
                "campusElevFt": away["campusElevFt"],
                "upwardShockFt": away_shock,
            },
            "x": x,
            "favors": favors,
            "favorsId": favors_id,
            "note": (
                f"Away climbs +{away_shock:.0f} ft vs home +{home_shock:.0f} ft"
                if x != 0
                else "Neither team climbs above its campus elevation (low-altitude venue)"
            ),
        })

    out = {
        "lens": "elevation",
        "specification": "x = max(0, V - C_away) - max(0, V - C_home) in feet (positive favors home)",
        "teams": teams_out,
        "firstRound": first_round,
    }
    out_path = ELEV_DIR / "current.json"
    out_path.write_text(json.dumps(out, indent=2) + "\n")
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    games = json.loads((ROOT / "src/data/history.json").read_text())
    gv = json.loads((DATA_DIR / "game_venues.json").read_text())
    tv = json.loads((DATA_DIR / "team_venues.json").read_text())
    locs = json.loads((DATA_DIR / "locations.json").read_text())
    build_feature_csv(games, gv, tv, locs)
    build_current_json(tv, locs)
