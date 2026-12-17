#!/usr/bin/env python3
"""Build feature.csv and current.json for the Defense Travels lens.

Pre-registered primary specification (100% coverage, strictly pre-bowl regular-season stats):
  For each team i in season s, let z_s(.) be the within-season z-score across all bowl teams:
    D_i = 0.50 * z_s(-papg_i) + 0.25 * z_s(takeawaysPerG_i) + 0.25 * z_s(sacksPerG_i)
    O_i = z_s(ppg_i)
    Identity_i = D_i - O_i
  Game feature (positive favors HOME):
    x = Identity_home - Identity_away

For 2026-27 current bracket teams (12 elite CFP teams), per-team z-scores use the 2019-2025
historical bowl-pool means and standard deviations (modern era with complete fumblesRecovered
reporting) so values sit on the same scale as historical bowl teams.
"""
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
OUT_DIR = Path(__file__).resolve().parent
DATA_DIR = OUT_DIR / "data"

TEAMS_2026 = {
    "61": {"seed": 1, "name": "Georgia", "abbr": "UGA"},
    "254": {"seed": 2, "name": "Utah", "abbr": "UTAH"},
    "87": {"seed": 3, "name": "Notre Dame", "abbr": "ND"},
    "154": {"seed": 4, "name": "Wake Forest", "abbr": "WAKE"},
    "251": {"seed": 5, "name": "Texas", "abbr": "TEX"},
    "2633": {"seed": 6, "name": "Tennessee", "abbr": "TENN"},
    "2390": {"seed": 7, "name": "Miami", "abbr": "MIA"},
    "252": {"seed": 8, "name": "BYU", "abbr": "BYU"},
    "84": {"seed": 9, "name": "Indiana", "abbr": "IU"},
    "2641": {"seed": 10, "name": "Texas Tech", "abbr": "TTU"},
    "2294": {"seed": 11, "name": "Iowa", "abbr": "IOWA"},
    "68": {"seed": 12, "name": "Boise State", "abbr": "BSU"},
}

R1_GAMES = [
    {"slot": "R1A", "espnId": "401874295", "home": "252", "away": "84", "venue": "LaVell Edwards Stadium, Provo, UT"},
    {"slot": "R1B", "espnId": "401874296", "home": "2633", "away": "2294", "venue": "Neyland Stadium, Knoxville, TN"},
    {"slot": "R1C", "espnId": "401874297", "home": "251", "away": "68", "venue": "DKR-Texas Memorial Stadium, Austin, TX"},
    {"slot": "R1D", "espnId": "401874298", "home": "2390", "away": "2641", "venue": "Hard Rock Stadium, Miami Gardens, FL"},
]


def mean_sd(vals: list[float]) -> tuple[float, float]:
    m = sum(vals) / len(vals)
    v = sum((x - m) ** 2 for x in vals) / len(vals)
    return m, math.sqrt(v) or 1.0


def build_prebowl_opp_ypp(history: list[dict], team_stats: dict, boxscores: dict) -> dict[tuple[int, str], float]:
    """Compute strictly pre-bowl opponent yards per play by subtracting bowl boxscores from ESPN full-season opp totals."""
    # Map (season, team_id) -> list of postseason opponent boxscore (yards, plays, pts) from history.json
    post_opp = defaultdict(lambda: {"games": 0, "yds": 0, "plays": 0, "pts": 0})
    hist_gp = {}
    for g in history:
        s = g["season"]
        eid = str(g["id"])
        bx = boxscores.get(eid) or {}
        for side, opp_side in (("home", "away"), ("away", "home")):
            tid = str(g[side]["id"])
            oid = str(g[opp_side]["id"])
            hist_gp[(s, tid)] = g[side]["f"]["gp"]
            obx = bx.get(oid)
            if obx and obx.get("totalYards") is not None and obx.get("plays") is not None:
                post_opp[(s, tid)]["games"] += 1
                post_opp[(s, tid)]["yds"] += obx["totalYards"]
                post_opp[(s, tid)]["plays"] += obx["plays"]
                post_opp[(s, tid)]["pts"] += g[opp_side]["score"]

    opp_ypp = {}
    for (s, tid), hgp in hist_gp.items():
        ts = team_stats.get(f"{s}:{tid}")
        if not ts or not ts.get("opp"):
            continue
        opp = ts["opp"]
        tot_yds = opp.get("rushing.totalYards")
        tot_plays = opp.get("rushing.totalOffensivePlays")
        opp_gp = opp.get("passing.teamGamesPlayed")
        if not tot_yds or not tot_plays or not opp_gp:
            continue
        po = post_opp[(s, tid)]
        # Only subtract postseason games when ESPN's opp_gp actually includes postseason games
        if opp_gp > hgp and po["games"] > 0:
            reg_yds = tot_yds - po["yds"]
            reg_plays = tot_plays - po["plays"]
        else:
            reg_yds = tot_yds
            reg_plays = tot_plays
        if reg_yds > 0 and reg_plays > 100:
            opp_ypp[(s, tid)] = reg_yds / reg_plays
    return opp_ypp


def main():
    history = json.loads((ROOT / "src/data/history.json").read_text())
    seed = json.loads((ROOT / "src/data/seed.json").read_text())
    team_stats = json.loads((DATA_DIR / "espn_team_stats.json").read_text())
    boxscores = json.loads((DATA_DIR / "espn_bowl_boxscores.json").read_text())

    # Deduplicate teams per season for unbiased within-season mean/SD (CFP teams appear multiple times)
    season_teams: dict[int, dict[str, dict]] = defaultdict(dict)
    for g in history:
        s = g["season"]
        for side in ("home", "away"):
            tid = str(g[side]["id"])
            if tid not in season_teams[s]:
                season_teams[s][tid] = g[side]["f"]

    # Within-season mean/SD for primary metrics
    season_norm = {}
    for s, tmap in season_teams.items():
        fs = list(tmap.values())
        season_norm[s] = {
            "papg": mean_sd([f["papg"] for f in fs]),
            "ppg": mean_sd([f["ppg"] for f in fs]),
            "takeawaysPerG": mean_sd([f["takeawaysPerG"] for f in fs]),
            "sacksPerG": mean_sd([f["sacksPerG"] for f in fs]),
            "ypp": mean_sd([f["ypp"] for f in fs if f["ypp"] > 0]),
        }

    def z_val(val: float, ms: tuple[float, float]) -> float:
        return (val - ms[0]) / ms[1]

    def primary_identity(f: dict, norm: dict) -> tuple[float, float, float]:
        d = (
            0.50 * z_val(-f["papg"], (-norm["papg"][0], norm["papg"][1]))
            + 0.25 * z_val(f["takeawaysPerG"], norm["takeawaysPerG"])
            + 0.25 * z_val(f["sacksPerG"], norm["sacksPerG"])
        )
        o = z_val(f["ppg"], norm["ppg"])
        return d - o, d, o

    # 1. Write primary feature.csv
    feature_path = OUT_DIR / "feature.csv"
    rows_primary = []
    for g in history:
        norm = season_norm[g["season"]]
        ih, _, _ = primary_identity(g["home"]["f"], norm)
        ia, _, _ = primary_identity(g["away"]["f"], norm)
        rows_primary.append((str(g["id"]), ih - ia))

    with open(feature_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "x"])
        for gid, x in rows_primary:
            w.writerow([gid, f"{x:.6f}"])
    print(f"Wrote {len(rows_primary)} rows to {feature_path}")

    # 2. Compute 2026-27 bracket current.json using modern-era (2019-2025) bowl-pool norm
    modern_fs = [f for s in range(2019, 2026) for f in season_teams[s].values()]
    modern_norm = {
        "papg": mean_sd([f["papg"] for f in modern_fs]),
        "ppg": mean_sd([f["ppg"] for f in modern_fs]),
        "takeawaysPerG": mean_sd([f["takeawaysPerG"] for f in modern_fs]),
        "sacksPerG": mean_sd([f["sacksPerG"] for f in modern_fs]),
    }

    teams_out = {}
    for tid, meta in TEAMS_2026.items():
        td = seed["teams"][tid]
        st = td["stats"]
        gs = td["games"]
        gp = len(gs)
        ppg = sum(x["pf"] for x in gs) / gp
        papg = sum(x["pa"] for x in gs) / gp
        sgp = st.get("general.gamesPlayed") or st.get("passing.teamGamesPlayed") or gp
        takeaways_pg = (st.get("defensiveInterceptions.interceptions", 0) + st.get("general.fumblesRecovered", 0)) / sgp
        sacks_pg = st.get("defensive.sacks", 0) / sgp
        f_cur = {"ppg": ppg, "papg": papg, "takeawaysPerG": takeaways_pg, "sacksPerG": sacks_pg}
        ident, d_score, o_score = primary_identity(f_cur, modern_norm)

        ts26 = team_stats.get(f"2026:{tid}") or {}
        opp = ts26.get("opp") or {}
        opp_ypp = round(opp["rushing.totalYards"] / opp["rushing.totalOffensivePlays"], 3) if opp.get("rushing.totalOffensivePlays") else None

        teams_out[tid] = {
            "id": tid,
            "seed": meta["seed"],
            "name": meta["name"],
            "abbr": meta["abbr"],
            "gp": gp,
            "ppg": round(ppg, 2),
            "papg": round(papg, 2),
            "takeawaysPerG": round(takeaways_pg, 2),
            "sacksPerG": round(sacks_pg, 2),
            "oppYpp": opp_ypp,
            "defenseScore": round(d_score, 3),
            "offenseScore": round(o_score, 3),
            "identity": round(ident, 3),
        }

    first_round_out = []
    for gm in R1_GAMES:
        h = teams_out[gm["home"]]
        a = teams_out[gm["away"]]
        x = round(h["identity"] - a["identity"], 3)
        favored = h["name"] if x >= 0 else a["name"]
        favored_id = h["id"] if x >= 0 else a["id"]
        odds = seed.get("odds", {}).get(gm["slot"], {})
        home_spread = odds.get("spreads", {}).get(h["id"], {}).get("current")
        first_round_out.append({
            "slot": gm["slot"],
            "espnId": gm["espnId"],
            "matchup": f"{a['name']} at {h['name']}",
            "venue": gm["venue"],
            "home": h["name"],
            "homeId": h["id"],
            "homeIdentity": h["identity"],
            "away": a["name"],
            "awayId": a["id"],
            "awayIdentity": a["identity"],
            "x": x,
            "lensFavors": favored,
            "lensFavorsId": favored_id,
            "homeSpreadCurrent": home_spread,
        })

    current_payload = {
        "lens": "defense-travels",
        "featureDefinition": "x = Identity_home - Identity_away, where Identity = D - O, D = 0.50*z(-papg) + 0.25*z(takeawaysPerG) + 0.25*z(sacksPerG), O = z(ppg). Standardized against 2019-2025 bowl-pool means/SDs.",
        "normReference": {
            "seasons": "2019-2025 bowl teams (n=" + str(len(modern_fs)) + ")",
            "papg": [round(modern_norm["papg"][0], 3), round(modern_norm["papg"][1], 3)],
            "ppg": [round(modern_norm["ppg"][0], 3), round(modern_norm["ppg"][1], 3)],
            "takeawaysPerG": [round(modern_norm["takeawaysPerG"][0], 3), round(modern_norm["takeawaysPerG"][1], 3)],
            "sacksPerG": [round(modern_norm["sacksPerG"][0], 3), round(modern_norm["sacksPerG"][1], 3)],
        },
        "teams": teams_out,
        "firstRound": first_round_out,
    }
    current_path = OUT_DIR / "current.json"
    current_path.write_text(json.dumps(current_payload, indent=2) + "\n")
    print(f"Wrote {current_path}")

    # 3. Also evaluate pre-registered secondary diagnostic variants via harness.run (for transparent reporting in README)
    sys.path.insert(0, str(ROOT / "research"))
    import harness

    def eval_variant(name: str, x_map: dict[str, float]):
        games = []
        for g in history:
            if g["spreadClose"] is None:
                continue
            m = g["home"]["score"] - g["away"]["score"]
            games.append({
                "season": g["season"],
                "id": g["id"],
                "spread": g["spreadClose"],
                "margin": m,
                "r": m + g["spreadClose"],
                "win": 1 if m > 0 else 0,
                "x": x_map.get(str(g["id"])),
            })
        res = harness.run(games)
        print(f"\n=== Variant: {name} ===")
        print(json.dumps(res, indent=2))
        return res

    # Variant A: Pure scoring identity z(-papg) - z(ppg)
    var_scoring = {}
    for g in history:
        norm = season_norm[g["season"]]
        ih = z_val(-g["home"]["f"]["papg"], (-norm["papg"][0], norm["papg"][1])) - z_val(g["home"]["f"]["ppg"], norm["ppg"])
        ia = z_val(-g["away"]["f"]["papg"], (-norm["papg"][0], norm["papg"][1])) - z_val(g["away"]["f"]["ppg"], norm["ppg"])
        var_scoring[str(g["id"])] = ih - ia
    eval_variant("Secondary 1: Pure scoring identity [z(-papg) - z(ppg)]", var_scoring)

    # Variant B: Raw defensive strength D_home - D_away (no offense subtraction)
    var_raw_def = {}
    for g in history:
        norm = season_norm[g["season"]]
        _, dh, _ = primary_identity(g["home"]["f"], norm)
        _, da, _ = primary_identity(g["away"]["f"], norm)
        var_raw_def[str(g["id"])] = dh - da
    eval_variant("Secondary 2: Raw defensive strength [D_home - D_away]", var_raw_def)

    # Variant C: Yards-allowed efficiency identity (242/487 games with ESPN opp yards/plays, bowl boxscores subtracted)
    opp_ypp = build_prebowl_opp_ypp(history, team_stats, boxscores)
    opp_ypp_by_season = defaultdict(list)
    for (s, tid), val in opp_ypp.items():
        opp_ypp_by_season[s].append(val)
    opp_ypp_norm = {s: mean_sd(vals) for s, vals in opp_ypp_by_season.items() if len(vals) >= 10}

    var_yds = {}
    for g in history:
        s = g["season"]
        hk = (s, str(g["home"]["id"]))
        ak = (s, str(g["away"]["id"]))
        if s not in opp_ypp_norm or hk not in opp_ypp or ak not in opp_ypp:
            continue
        fh, fa = g["home"]["f"], g["away"]["f"]
        if fh["ypp"] <= 0 or fa["ypp"] <= 0:
            continue
        norm = season_norm[s]
        oy_norm = opp_ypp_norm[s]
        dh = 0.50 * z_val(-fh["papg"], (-norm["papg"][0], norm["papg"][1])) + 0.25 * z_val(-opp_ypp[hk], (-oy_norm[0], oy_norm[1])) + 0.25 * z_val(fh["takeawaysPerG"], norm["takeawaysPerG"])
        da = 0.50 * z_val(-fa["papg"], (-norm["papg"][0], norm["papg"][1])) + 0.25 * z_val(-opp_ypp[ak], (-oy_norm[0], oy_norm[1])) + 0.25 * z_val(fa["takeawaysPerG"], norm["takeawaysPerG"])
        oh = 0.50 * z_val(fh["ppg"], norm["ppg"]) + 0.50 * z_val(fh["ypp"], norm["ypp"])
        oa = 0.50 * z_val(fa["ppg"], norm["ppg"]) + 0.50 * z_val(fa["ypp"], norm["ypp"])
        var_yds[str(g["id"])] = (dh - oh) - (da - oa)
    eval_variant("Secondary 3: Yards-allowed efficiency identity (pre-bowl opp YPP subset)", var_yds)


if __name__ == "__main__":
    main()
