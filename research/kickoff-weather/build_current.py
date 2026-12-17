#!/usr/bin/env python3
"""Step 4: Compute the kickoff-weather feature for the 12 teams in the 2026-27 CFP bracket
and the 4 first-round games (BYU-Indiana, Tennessee-Iowa, Texas-Boise State, Miami-Texas Tech)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"

BRACKET_TEAMS = [
    {"id": "61", "seed": 1, "name": "Georgia", "abbr": "UGA", "city": "Athens, GA"},
    {"id": "254", "seed": 2, "name": "Utah", "abbr": "UTAH", "city": "Salt Lake City, UT"},
    {"id": "87", "seed": 3, "name": "Notre Dame", "abbr": "ND", "city": "South Bend, IN"},
    {"id": "154", "seed": 4, "name": "Wake Forest", "abbr": "WAKE", "city": "Winston-Salem, NC"},
    {"id": "251", "seed": 5, "name": "Texas", "abbr": "TEX", "city": "Austin, TX"},
    {"id": "2633", "seed": 6, "name": "Tennessee", "abbr": "TENN", "city": "Knoxville, TN"},
    {"id": "2390", "seed": 7, "name": "Miami", "abbr": "MIA", "city": "Coral Gables, FL"},
    {"id": "252", "seed": 8, "name": "BYU", "abbr": "BYU", "city": "Provo, UT"},
    {"id": "84", "seed": 9, "name": "Indiana", "abbr": "IU", "city": "Bloomington, IN"},
    {"id": "2641", "seed": 10, "name": "Texas Tech", "abbr": "TTU", "city": "Lubbock, TX"},
    {"id": "2294", "seed": 11, "name": "Iowa", "abbr": "IOWA", "city": "Iowa City, IA"},
    {"id": "68", "seed": 12, "name": "Boise State", "abbr": "BSU", "city": "Boise, ID"},
]

FIRST_ROUND = [
    {"slot": "R1A", "matchup": "BYU vs Indiana", "home_id": "252", "away_id": "84", "venue": "LaVell Edwards Stadium", "city": "Provo, UT", "indoor": False},
    {"slot": "R1B", "matchup": "Tennessee vs Iowa", "home_id": "2633", "away_id": "2294", "venue": "Neyland Stadium", "city": "Knoxville, TN", "indoor": False},
    {"slot": "R1C", "matchup": "Texas vs Boise State", "home_id": "251", "away_id": "68", "venue": "DKR-Texas Memorial Stadium", "city": "Austin, TX", "indoor": False},
    {"slot": "R1D", "matchup": "Miami vs Texas Tech", "home_id": "2390", "away_id": "2641", "venue": "Hard Rock Stadium", "city": "Miami Gardens, FL", "indoor": False},
]


def main():
    seed = json.loads((ROOT / "src/data/seed.json").read_text())
    clim = json.loads((DATA_DIR / "team_climate_nasa_2004_2013.json").read_text())
    weather = seed["weather"]
    odds = seed.get("odds") or {}

    teams_by_id = {}
    for t in BRACKET_TEAMS:
        c = clim[t["id"]]
        teams_by_id[t["id"]] = {
            **t,
            "dec_temp_mean_f": c["dec_temp_mean_f"],
            "dec_apparent_mean_f": c["dec_apparent_mean_f"],
            "dec_wind_mean_mph": c["dec_wind_mean_mph"],
        }

    r1_games = []
    for g in FIRST_ROUND:
        w = weather[g["slot"]]
        h = teams_by_id[g["home_id"]]
        a = teams_by_id[g["away_id"]]
        t_eff = 72.0 if g["indoor"] else float(w["feelsF"])
        shock_h = 0.0 if g["indoor"] else round(max(0.0, h["dec_temp_mean_f"] - t_eff), 2)
        shock_a = 0.0 if g["indoor"] else round(max(0.0, a["dec_temp_mean_f"] - t_eff), 2)
        x = round(shock_a - shock_h, 2)
        if x > 0:
            favored_id, favored_name = h["id"], h["name"]
        elif x < 0:
            favored_id, favored_name = a["id"], a["name"]
        else:
            favored_id, favored_name = None, "Neutral (tie)"

        game_odds = odds.get(g["slot"], {})
        r1_games.append({
            "slot": g["slot"],
            "matchup": g["matchup"],
            "venue": g["venue"],
            "city": g["city"],
            "indoor": g["indoor"],
            "forecast": {
                "source": w.get("source"),
                "temp_f": w.get("tempF"),
                "apparent_f": w.get("feelsF"),
                "wind_mph": w.get("windMph"),
                "summary": w.get("summary"),
            },
            "home": {
                "id": h["id"],
                "name": h["name"],
                "abbr": h["abbr"],
                "dec_temp_mean_f": h["dec_temp_mean_f"],
                "cold_shock_f": shock_h,
            },
            "away": {
                "id": a["id"],
                "name": a["name"],
                "abbr": a["abbr"],
                "dec_temp_mean_f": a["dec_temp_mean_f"],
                "cold_shock_f": shock_a,
            },
            "x": x,
            "favored_id": favored_id,
            "favored": favored_name,
            "vegas_details": game_odds.get("details"),
        })

    out = {
        "lens": "kickoff-weather",
        "feature_definition": "x = shock_away - shock_home (positive favors home), where shock_i = 0 if indoor else max(0, T_dec_i - T_apparent_kickoff)",
        "climate_baseline": "NASA POWER MERRA-2 2004-2013 December mean temperature (F)",
        "forecast_source": "src/data/seed.json (updatedAt: " + seed.get("updatedAt", "") + ")",
        "teams": teams_by_id,
        "first_round": r1_games,
        "later_rounds_note": "Peach, Cotton, Fiesta, Sugar, and National Championship are all indoors (dome -> x = 0, neutralized). Rose Bowl (outdoor, Pasadena climatology 48.0F feels-like) and Orange Bowl (outdoor, Miami Gardens climatology 58.8F feels-like) remain weather-active if a warm-climate team faces a colder-climate team.",
    }

    out_path = HERE / "current.json"
    out_path.write_text(json.dumps(out, indent=2) + "\n")
    print(f"Wrote {out_path}\n")
    print("12 Bracket Teams (2004-2013 December Mean Temp):")
    for t in sorted(teams_by_id.values(), key=lambda z: z["dec_temp_mean_f"]):
        print(f"  #{t['seed']:<2} {t['name']:<14} ({t['city']:<20}): {t['dec_temp_mean_f']:5.1f} F")
    print("\nFirst-Round Games:")
    for g in r1_games:
        print(
            f"  {g['slot']} {g['matchup']:<22} | feels={g['forecast']['apparent_f']:4.1f}F wind={g['forecast']['wind_mph']:4.1f}mph | "
            f"shock_H={g['home']['cold_shock_f']:4.1f} shock_A={g['away']['cold_shock_f']:4.1f} | "
            f"x={g['x']:+6.2f} -> favors {g['favored']} (Vegas: {g['vegas_details']})"
        )


if __name__ == "__main__":
    main()
