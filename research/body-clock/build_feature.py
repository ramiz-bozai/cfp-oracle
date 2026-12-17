#!/usr/bin/env python3
"""Build Body Clock lens feature.csv, sensitivity variants, and current.json for 2026-27 CFP bracket.

Pre-registered primary specification (chosen before examining historical ATS outcomes):
  For each team i in a game with UTC kickoff hour u and venue Standard Time offset tz_v:
    h_i       = (u + tz_i) mod 24           # team's body-clock kickoff hour (Dec/Jan = Standard Time)
    strain_i  = |tz_v - tz_i| + |h_i - 17|  # time zones crossed + hours from 5:00 PM circadian peak
  Feature:
    x = strain_away - strain_home           # positive x favors the HOME team (less body-clock strain)
"""
import csv
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"

# Standard Time (Dec/Jan) UTC offsets by US state (for non-split states or majority zone)
STATE_DEFAULT_TZ = {
    # Eastern (-5)
    "CT": -5, "DC": -5, "DE": -5, "FL": -5, "GA": -5, "IN": -5, "KY": -5,
    "MA": -5, "MD": -5, "ME": -5, "MI": -5, "NC": -5, "NH": -5, "NJ": -5,
    "NY": -5, "OH": -5, "PA": -5, "RI": -5, "SC": -5, "VA": -5, "VT": -5,
    "WV": -5,
    # Central (-6)
    "AL": -6, "AR": -6, "IA": -6, "IL": -6, "KS": -6, "LA": -6, "MN": -6,
    "MO": -6, "MS": -6, "ND": -6, "NE": -6, "OK": -6, "SD": -6, "TN": -6,
    "TX": -6, "WI": -6,
    # Mountain (-7) — note AZ does not observe DST, so in Dec/Jan AZ == MST (-7)
    "AZ": -7, "CO": -7, "ID": -7, "MT": -7, "NM": -7, "UT": -7, "WY": -7,
    # Pacific (-8)
    "CA": -8, "NV": -8, "OR": -8, "WA": -8,
    # Alaska (-9) & Hawaii (-10)
    "AK": -9, "HI": -10,
}

# Explicit city-level overrides for split-timezone states and international venues
CITY_STATE_TZ_OVERRIDES = {
    ("Moscow", "ID"): -8,          # Northern Idaho panhandle (Pacific)
    ("Bowling Green", "KY"): -6,   # Western Kentucky (Central)
    ("Knoxville", "TN"): -5,       # East Tennessee (Eastern)
    ("El Paso", "TX"): -7,         # West Texas / Sun Bowl (Mountain)
    ("Nassau", ""): -5,            # Bahamas Bowl (EST in Dec/Jan)
}

# Single game in ESPN summary API with null venue metadata:
# 401135269 = 2019 SoFi Hawai'i Bowl (Hawai'i vs BYU, Aloha Stadium, Honolulu, HI)
GAME_VENUE_FALLBACK = {
    "401135269": {"city": "Honolulu", "state": "HI", "country": "USA", "fullName": "Aloha Stadium"},
}


def resolve_tz(city, state, country=""):
    city = (city or "").strip()
    state = (state or "").strip()
    if (city, state) in CITY_STATE_TZ_OVERRIDES:
        return CITY_STATE_TZ_OVERRIDES[(city, state)]
    if country == "Bahamas":
        return -5
    if state in STATE_DEFAULT_TZ:
        return STATE_DEFAULT_TZ[state]
    raise ValueError(f"Unknown timezone for city={city!r}, state={state!r}, country={country!r}")


def utc_hour(iso_str):
    dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    return dt.hour + dt.minute / 60.0


def body_clock_hour(u_hr, team_tz):
    h = (u_hr + team_tz) % 24.0
    # Guard against any late-night game crossing midnight in body-clock time
    if h < 4.0:
        h += 24.0
    return h


def compute_metrics(u_hr, venue_tz, home_tz, away_tz):
    h_home = body_clock_hour(u_hr, home_tz)
    h_away = body_clock_hour(u_hr, away_tz)
    tz_cross_home = abs(venue_tz - home_tz)
    tz_cross_away = abs(venue_tz - away_tz)
    east_home = max(0, venue_tz - home_tz)
    east_away = max(0, venue_tz - away_tz)
    peak_dist_home = abs(h_home - 17.0)
    peak_dist_away = abs(h_away - 17.0)
    early_home = max(0.0, 13.0 - h_home)
    early_away = max(0.0, 13.0 - h_away)

    strain_home = tz_cross_home + peak_dist_home
    strain_away = tz_cross_away + peak_dist_away

    return {
        "h_home": round(h_home, 3),
        "h_away": round(h_away, 3),
        "tz_cross_home": tz_cross_home,
        "tz_cross_away": tz_cross_away,
        "strain_home": round(strain_home, 3),
        "strain_away": round(strain_away, 3),
        # Primary pre-registered feature (positive favors HOME)
        "primary": round(strain_away - strain_home, 4),
        # Secondary pre-specified sensitivity variants (positive favors HOME)
        "tz_crossed_only": round(tz_cross_away - tz_cross_home, 4),
        "peak_dist_only": round(peak_dist_away - peak_dist_home, 4),
        "eastward_only": round(east_away - east_home, 4),
        "early_kickoff_only": round(early_away - early_home, 4),
    }


def main():
    history = json.loads((ROOT / "src/data/history.json").read_text())
    game_venues = json.loads((DATA_DIR / "game_venues.json").read_text())
    team_locs = json.loads((DATA_DIR / "team_locations.json").read_text())

    # Resolve team timezones
    team_tz = {}
    for tid, info in team_locs.items():
        team_tz[tid] = resolve_tz(info.get("city"), info.get("state"), info.get("country") or "")

    # Save resolved team timezone lookup for transparency
    team_tz_table = {
        tid: {
            "name": team_locs[tid].get("displayName"),
            "city": team_locs[tid].get("city"),
            "state": team_locs[tid].get("state"),
            "tz_standard": team_tz[tid],
        }
        for tid in sorted(team_tz, key=lambda k: int(k))
    }
    (DATA_DIR / "team_timezones.json").write_text(json.dumps(team_tz_table, indent=2) + "\n")

    variants_dir = DATA_DIR / "variants"
    variants_dir.mkdir(exist_ok=True)

    rows_primary = []
    variant_names = ["tz_crossed_only", "peak_dist_only", "eastward_only", "early_kickoff_only"]
    rows_variants = {v: [] for v in variant_names}
    game_details = []

    for g in history:
        gid = g["id"]
        vinfo = game_venues[gid]
        if not vinfo.get("city") and gid in GAME_VENUE_FALLBACK:
            vinfo = GAME_VENUE_FALLBACK[gid]
        v_tz = resolve_tz(vinfo.get("city"), vinfo.get("state"), vinfo.get("country") or "")
        h_tz = team_tz[g["home"]["id"]]
        a_tz = team_tz[g["away"]["id"]]
        u_hr = utc_hour(g["date"])

        m = compute_metrics(u_hr, v_tz, h_tz, a_tz)
        rows_primary.append((gid, m["primary"]))
        for vn in variant_names:
            rows_variants[vn].append((gid, m[vn]))
        game_details.append({
            "id": gid,
            "season": g["season"],
            "date": g["date"],
            "label": g["label"],
            "venue_city": vinfo.get("city"),
            "venue_state": vinfo.get("state"),
            "venue_tz": v_tz,
            "home": g["home"]["name"],
            "home_tz": h_tz,
            "away": g["away"]["name"],
            "away_tz": a_tz,
            **m,
        })

    # Write primary feature.csv
    with open(HERE / "feature.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "x"])
        for gid, x in rows_primary:
            w.writerow([gid, x])

    # Write variant CSVs
    for vn in variant_names:
        with open(variants_dir / f"{vn}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "x"])
            for gid, x in rows_variants[vn]:
                w.writerow([gid, x])

    (DATA_DIR / "game_body_clock.json").write_text(json.dumps(game_details, indent=2) + "\n")

    nonzero = sum(1 for _, x in rows_primary if x != 0)
    print(f"Wrote feature.csv: {len(rows_primary)} games (100% coverage), {nonzero} non-zero differentials.")

    # Build current.json for 2026-27 CFP bracket (exact teams, venues, kickoffs from src/lib/bracket.ts)
    bracket_teams = {
        "61":   {"seed": 1,  "name": "Georgia",      "abbr": "UGA",  "city": "Athens, GA",        "tz": -5},
        "254":  {"seed": 2,  "name": "Utah",         "abbr": "UTAH", "city": "Salt Lake City, UT","tz": -7},
        "87":   {"seed": 3,  "name": "Notre Dame",   "abbr": "ND",   "city": "South Bend, IN",    "tz": -5},
        "154":  {"seed": 4,  "name": "Wake Forest",  "abbr": "WAKE", "city": "Winston-Salem, NC", "tz": -5},
        "251":  {"seed": 5,  "name": "Texas",        "abbr": "TEX",  "city": "Austin, TX",        "tz": -6},
        "2633": {"seed": 6,  "name": "Tennessee",    "abbr": "TENN", "city": "Knoxville, TN",     "tz": -5},
        "2390": {"seed": 7,  "name": "Miami",        "abbr": "MIA",  "city": "Coral Gables, FL",  "tz": -5},
        "252":  {"seed": 8,  "name": "BYU",          "abbr": "BYU",  "city": "Provo, UT",         "tz": -7},
        "84":   {"seed": 9,  "name": "Indiana",      "abbr": "IU",   "city": "Bloomington, IN",   "tz": -5},
        "2641": {"seed": 10, "name": "Texas Tech",   "abbr": "TTU",  "city": "Lubbock, TX",       "tz": -6},
        "2294": {"seed": 11, "name": "Iowa",         "abbr": "IOWA", "city": "Iowa City, IA",     "tz": -6},
        "68":   {"seed": 12, "name": "Boise State",  "abbr": "BSU",  "city": "Boise, ID",         "tz": -7},
    }
    # Verify our team_tz matches bracket.ts for all 12 teams
    for tid, info in bracket_teams.items():
        if tid in team_tz:
            assert team_tz[tid] == info["tz"], f"TZ mismatch for {tid}: {team_tz[tid]} vs {info['tz']}"

    r1_games = [
        {"slot": "R1A", "espnId": "401874295", "home": "252",  "away": "84",   "venue": "LaVell Edwards Stadium",     "city": "Provo, UT",         "venue_tz": -7, "kickoff": "2026-12-19T01:00:00Z"},
        {"slot": "R1B", "espnId": "401874296", "home": "2633", "away": "2294", "venue": "Neyland Stadium",            "city": "Knoxville, TN",     "venue_tz": -5, "kickoff": "2026-12-19T17:00:00Z"},
        {"slot": "R1C", "espnId": "401874297", "home": "251",  "away": "68",   "venue": "DKR–Texas Memorial Stadium", "city": "Austin, TX",        "venue_tz": -6, "kickoff": "2026-12-19T20:30:00Z"},
        {"slot": "R1D", "espnId": "401874298", "home": "2390", "away": "2641", "venue": "Hard Rock Stadium",          "city": "Miami Gardens, FL", "venue_tz": -5, "kickoff": "2026-12-20T00:30:00Z"},
    ]

    r1_out = []
    team_r1_strain = {}
    for g in r1_games:
        h_info = bracket_teams[g["home"]]
        a_info = bracket_teams[g["away"]]
        u_hr = utc_hour(g["kickoff"])
        m = compute_metrics(u_hr, g["venue_tz"], h_info["tz"], a_info["tz"])
        x = m["primary"]
        if x > 0:
            favored = h_info["name"]
            favored_id = g["home"]
        elif x < 0:
            favored = a_info["name"]
            favored_id = g["away"]
        else:
            favored = "Even"
            favored_id = None

        team_r1_strain[g["home"]] = {
            "slot": g["slot"],
            "role": "home",
            "tz_crossed": m["tz_cross_home"],
            "body_clock_kickoff_hr": m["h_home"],
            "strain_hours": m["strain_home"],
        }
        team_r1_strain[g["away"]] = {
            "slot": g["slot"],
            "role": "away",
            "tz_crossed": m["tz_cross_away"],
            "body_clock_kickoff_hr": m["h_away"],
            "strain_hours": m["strain_away"],
        }
        r1_out.append({
            "slot": g["slot"],
            "espnId": g["espnId"],
            "matchup": f"{h_info['name']} vs {a_info['name']}",
            "home_id": g["home"],
            "home": h_info["name"],
            "home_tz": h_info["tz"],
            "away_id": g["away"],
            "away": a_info["name"],
            "away_tz": a_info["tz"],
            "venue": g["venue"],
            "venue_city": g["city"],
            "venue_tz": g["venue_tz"],
            "kickoff_utc": g["kickoff"],
            "home_body_clock_hr": m["h_home"],
            "away_body_clock_hr": m["h_away"],
            "home_tz_crossed": m["tz_cross_home"],
            "away_tz_crossed": m["tz_cross_away"],
            "home_strain": m["strain_home"],
            "away_strain": m["strain_away"],
            "x": x,
            "favored": favored,
            "favored_id": favored_id,
        })

    # Bye teams (quarterfinal scheduled venues/kickoffs from src/lib/bracket.ts)
    qf_bye = {
        "61":  {"slot": "PEACH",  "venue": "Mercedes-Benz Stadium", "city": "Atlanta, GA",   "venue_tz": -5, "kickoff": "2027-01-01T21:00:00Z"},
        "254": {"slot": "FIESTA", "venue": "State Farm Stadium",    "city": "Glendale, AZ",  "venue_tz": -7, "kickoff": "2026-12-31T00:30:00Z"},
        "87":  {"slot": "COTTON", "venue": "AT&T Stadium",          "city": "Arlington, TX", "venue_tz": -6, "kickoff": "2027-01-01T17:00:00Z"},
        "154": {"slot": "ROSE",   "venue": "Rose Bowl",             "city": "Pasadena, CA",  "venue_tz": -8, "kickoff": "2027-01-02T01:00:00Z"},
    }
    teams_out = {}
    for tid, info in sorted(bracket_teams.items(), key=lambda kv: kv[1]["seed"]):
        entry = {
            "id": tid,
            "seed": info["seed"],
            "name": info["name"],
            "abbr": info["abbr"],
            "home_city": info["city"],
            "home_tz": info["tz"],
        }
        if tid in team_r1_strain:
            entry["next_game"] = team_r1_strain[tid]
        else:
            q = qf_bye[tid]
            u_hr = utc_hour(q["kickoff"])
            h_bc = body_clock_hour(u_hr, info["tz"])
            tzc = abs(q["venue_tz"] - info["tz"])
            entry["next_game"] = {
                "slot": q["slot"],
                "role": "bye_qf",
                "venue": q["venue"],
                "venue_city": q["city"],
                "venue_tz": q["venue_tz"],
                "kickoff_utc": q["kickoff"],
                "tz_crossed": tzc,
                "body_clock_kickoff_hr": round(h_bc, 3),
                "strain_hours": round(tzc + abs(h_bc - 17.0), 3),
            }
        teams_out[tid] = entry

    current = {
        "lens": "body-clock",
        "season": "2026-27",
        "feature_definition": "x = strain_away - strain_home, where strain_i = |venue_tz - team_tz| + |body_clock_kickoff_hr - 17.0| (hours; positive x favors home team)",
        "teams": teams_out,
        "first_round": r1_out,
    }
    (HERE / "current.json").write_text(json.dumps(current, indent=2) + "\n")
    print("Wrote current.json for 12 bracket teams and 4 first-round games.")


if __name__ == "__main__":
    main()
