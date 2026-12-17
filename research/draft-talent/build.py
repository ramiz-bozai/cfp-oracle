#!/usr/bin/env python3
"""Build feature.csv, variant diagnostics, and current.json for the draft-talent lens.

Pre-registered primary specification:
  x = ActiveDraftVal(home) - ActiveDraftVal(away)
where each player drafted from a school in the immediately following NFL Draft (season + 1)
at overall pick p receives value V(p) = ln(265 / p). Non-OL/LS drafted players who do not
appear in the game's ESPN boxscore are excluded as bowl opt-outs/absences (when the game
has a non-empty boxscore). Positive x favors the HOME team.
"""
import csv
import json
import math
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
LENS_DIR = Path(__file__).resolve().parent
DATA_DIR = LENS_DIR / "data"

# Allow importing harness.py for variant comparison (harness.py is never modified)
sys.path.insert(0, str(ROOT / "research"))
import harness  # noqa: E402

# Explicit ESPN team name -> nflverse (Pro-Football-Reference) college name mapping
ESPN_TO_PFR = {
    "App State": "Appalachian St.",
    "Appalachian State": "Appalachian St.",
    "Arizona State": "Arizona St.",
    "Arkansas State": "Arkansas St.",
    "Ball State": "Ball St.",
    "Boise State": "Boise St.",
    "Boston College": "Boston Col.",
    "Colorado State": "Colorado St.",
    "Florida Intl": "Florida International",
    "Florida State": "Florida St.",
    "Fresno State": "Fresno St.",
    "Georgia State": "Georgia St.",
    "Hawai'i": "Hawaii",
    "Iowa State": "Iowa St.",
    "Jacksonville State": "Jacksonville St.",
    "Kansas State": "Kansas St.",
    "Kennesaw State": "Kennesaw St.",
    "Kent State": "Kent St.",
    "Miami": "Miami (FL)",
    "Michigan State": "Michigan St.",
    "Middle Tennessee": "Middle Tenn. St.",
    "Mississippi State": "Mississippi St.",
    "NC State": "North Carolina St.",
    "New Mexico State": "New Mexico St.",
    "Ohio State": "Ohio St.",
    "Oklahoma State": "Oklahoma St.",
    "Ole Miss": "Mississippi",
    "Oregon State": "Oregon St.",
    "Penn State": "Penn St.",
    "Sam Houston": "Sam Houston St.",
    "San Diego State": "San Diego St.",
    "San Jose State": "San Jose St.",
    "San José State": "San Jose St.",
    "Southern Mississippi": "Southern Miss",
    "Texas State": "Texas St.",
    "UAB": "Ala-Birmingham",
    "UCF": "Central Florida",
    "UConn": "Connecticut",
    "UTEP": "Texas-El Paso",
    "UTSA": "Texas-San Antonio",
    "UT San Antonio": "Texas-San Antonio",
    "Utah State": "Utah St.",
    "Washington State": "Washington St.",
}

OL_POSITIONS = {"OL", "T", "G", "C", "OT", "OG", "IOL", "LS"}
SUFFIX_RE = re.compile(r"\b(jr|sr|ii|iii|iv|v)\b", re.I)


def norm_name(name: str) -> str:
    s = name.lower().replace("'", "").replace("’", "").replace(".", " ").replace("-", " ")
    s = SUFFIX_RE.sub("", s)
    s = re.sub(r"[^a-z ]+", " ", s)
    return " ".join(s.split())


def player_in_boxscore(pfr_name: str, box_names: list[str]) -> bool:
    if not box_names:
        return True
    target = norm_name(pfr_name)
    t_parts = target.split()
    if not t_parts:
        return False
    t_first, t_last = t_parts[0], t_parts[-1]

    normed_box = [norm_name(bn) for bn in box_names]
    # 1. Exact normalized match
    if target in normed_box:
        return True
    # 2. Same last name + matching first initial (handles Cam/Cameron, De'Von/Devon, DJ/D.J., etc.)
    for bn in normed_box:
        b_parts = bn.split()
        if not b_parts:
            continue
        if b_parts[-1] == t_last and b_parts[0][0] == t_first[0]:
            return True
    # 3. Hyphenated / multi-word last name overlap with exact first name
    for bn in normed_box:
        b_parts = bn.split()
        if len(b_parts) >= 2 and b_parts[0] == t_first and (t_last in b_parts[1:] or b_parts[-1] in t_parts[1:]):
            return True
    return False


def pick_value(pick_num: int) -> float:
    return math.log(265.0 / max(1, min(264, pick_num)))


def map_school(espn_name: str) -> str:
    return ESPN_TO_PFR.get(espn_name, espn_name)


def load_draft_picks():
    """Return dict[(draft_year, pfr_college)] -> list of pick dicts."""
    by_year_school = defaultdict(list)
    all_colleges = set()
    with open(DATA_DIR / "nflverse_draft_picks.csv") as f:
        for row in csv.DictReader(f):
            yr = int(row["season"])
            if yr < 2011:
                continue
            col = (row["college"] or "").strip()
            all_colleges.add(col)
            by_year_school[(yr, col)].append({
                "round": int(row["round"]),
                "pick": int(row["pick"]),
                "name": row["pfr_player_name"].strip(),
                "position": (row["position"] or "").strip().upper(),
                "category": (row["category"] or "").strip().upper(),
                "side": (row["side"] or "").strip().upper(),
            })
    return by_year_school, all_colleges


def is_ol_or_ls(p: dict) -> bool:
    return p["position"] in OL_POSITIONS or p["category"] in OL_POSITIONS


def is_observable_in_boxscore(p: dict, has_defensive: bool) -> bool:
    """Return True if this player's position is tracked in the game's ESPN boxscore."""
    if is_ol_or_ls(p):
        return False
    if p["side"] == "D" or p["category"] in {"DL", "LB", "DB"}:
        return has_defensive
    return True


def team_active_draft(draft_picks_list: list[dict], box_entry: dict, max_pick: int | None = None):
    """Return (active_val, total_val, active_cnt, total_cnt, optout_cnt, observable_cnt)."""
    box_names = box_entry.get("players", []) if isinstance(box_entry, dict) else []
    has_def = bool(box_entry.get("has_defensive", False)) if isinstance(box_entry, dict) else False
    has_box = len(box_names) > 0

    active_val = total_val = 0.0
    active_cnt = total_cnt = optout_cnt = observable_cnt = 0
    for p in draft_picks_list:
        if max_pick is not None and p["pick"] > max_pick:
            continue
        v = pick_value(p["pick"])
        total_val += v
        total_cnt += 1
        obs = has_box and is_observable_in_boxscore(p, has_def)
        if obs:
            observable_cnt += 1
        if not obs or player_in_boxscore(p["name"], box_names):
            active_val += v
            active_cnt += 1
        else:
            optout_cnt += 1
    return active_val, total_val, active_cnt, total_cnt, optout_cnt, observable_cnt


def build_historical():
    history = json.loads((ROOT / "src/data/history.json").read_text())
    bp = json.loads((DATA_DIR / "bowl_participants.json").read_text())
    by_ys, all_colleges = load_draft_picks()

    # Verify every team in history.json maps cleanly
    unmapped = []
    for g in history:
        for side in ("home", "away"):
            pfr = map_school(g[side]["name"])
            if pfr not in all_colleges and pfr not in {"Army", "Howard", "Kennesaw St.", "Sam Houston St."}:
                unmapped.append((g[side]["id"], g[side]["name"], pfr))
    if unmapped:
        print("WARNING unmapped schools:", sorted(set(unmapped)))

    primary_rows = []
    variant_maps = {
        "primary_active_value": {},
        "unadjusted_value": {},
        "trailing_3yr_pipeline": {},
        "active_count": {},
        "top168_active_value": {},
    }

    stats = {
        "total_games": len(history),
        "games_with_boxscore": 0,
        "total_drafted_team_appearances": 0,
        "total_optout_detected": 0,
        "cfp_games": 0,
        "cfp_optout_detected": 0,
        "cfp_drafted_non_ol": 0,
        "non_cfp_optout_detected": 0,
        "non_cfp_drafted_non_ol": 0,
        "by_era_optout_rate": defaultdict(lambda: [0, 0]),  # [optout, non_ol_total]
    }

    for g in history:
        gid = g["id"]
        season = g["season"]
        draft_year = season + 1
        game_bp = bp.get(gid, {})

        h_name = map_school(g["home"]["name"])
        a_name = map_school(g["away"]["name"])
        h_box = game_bp.get(g["home"]["id"], {})
        a_box = game_bp.get(g["away"]["id"], {})
        h_has = bool(h_box.get("players")) if isinstance(h_box, dict) else False
        a_has = bool(a_box.get("players")) if isinstance(a_box, dict) else False
        if h_has and a_has:
            stats["games_with_boxscore"] += 1

        h_picks = by_ys.get((draft_year, h_name), [])
        a_picks = by_ys.get((draft_year, a_name), [])

        h_act, h_tot, h_acnt, h_tcnt, h_opt, h_obs = team_active_draft(h_picks, h_box)
        a_act, a_tot, a_acnt, a_tcnt, a_opt, a_obs = team_active_draft(a_picks, a_box)

        h_act168, _, _, _, _, _ = team_active_draft(h_picks, h_box, max_pick=168)
        a_act168, _, _, _, _, _ = team_active_draft(a_picks, a_box, max_pick=168)

        # Strictly pre-game trailing 3-year draft pipeline (drafts season, season-1, season-2)
        h_trail = sum(pick_value(p["pick"]) for y in (season, season - 1, season - 2) for p in by_ys.get((y, h_name), []))
        a_trail = sum(pick_value(p["pick"]) for y in (season, season - 1, season - 2) for p in by_ys.get((y, a_name), []))

        # Track opt-out diagnostics (over observable drafted players only)
        if h_has and a_has:
            obs_tot = h_obs + a_obs
            opts = h_opt + a_opt
            stats["total_drafted_team_appearances"] += h_tcnt + a_tcnt
            stats["total_optout_detected"] += opts
            era = "2014-2017" if season <= 2017 else ("2018-2021" if season <= 2021 else "2022-2025")
            stats["by_era_optout_rate"][era][0] += opts
            stats["by_era_optout_rate"][era][1] += obs_tot
            if g.get("cfp"):
                stats["cfp_games"] += 1
                stats["cfp_optout_detected"] += opts
                stats["cfp_drafted_non_ol"] += obs_tot
            else:
                stats["non_cfp_optout_detected"] += opts
                stats["non_cfp_drafted_non_ol"] += obs_tot

        x_primary = round(h_act - a_act, 4)
        primary_rows.append((gid, x_primary))
        variant_maps["primary_active_value"][gid] = x_primary
        variant_maps["unadjusted_value"][gid] = round(h_tot - a_tot, 4)
        variant_maps["trailing_3yr_pipeline"][gid] = round(h_trail - a_trail, 4)
        variant_maps["active_count"][gid] = float(h_acnt - a_acnt)
        variant_maps["top168_active_value"][gid] = round(h_act168 - a_act168, 4)

    # Write feature.csv (primary specification)
    feat_path = LENS_DIR / "feature.csv"
    with open(feat_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "x"])
        for gid, x in primary_rows:
            w.writerow([gid, x])
    print(f"Wrote {len(primary_rows)} rows to {feat_path}")

    # Run harness in-memory on all pre-registered variants for transparent reporting
    base_games = [g for g in history if g["spreadClose"] is not None]
    variant_results = {}
    for vname, vmap in variant_maps.items():
        g_in = []
        for g in base_games:
            m = g["home"]["score"] - g["away"]["score"]
            g_in.append({
                "season": g["season"],
                "id": g["id"],
                "spread": g["spreadClose"],
                "margin": m,
                "r": m + g["spreadClose"],
                "win": 1 if m > 0 else 0,
                "x": vmap.get(g["id"]),
            })
        variant_results[vname] = harness.run(g_in)

    # Also compute CFP vs non-CFP correlation diagnostic for primary
    cfp_sub = []
    non_cfp_sub = []
    for g in base_games:
        m = g["home"]["score"] - g["away"]["score"]
        r = m + g["spreadClose"]
        x = variant_maps["primary_active_value"][g["id"]]
        (cfp_sub if g.get("cfp") else non_cfp_sub).append((x, r))
    stats["cfp_corr_with_ats"] = round(harness.pearson([a for a, _ in cfp_sub], [b for _, b in cfp_sub]), 4)
    stats["non_cfp_corr_with_ats"] = round(harness.pearson([a for a, _ in non_cfp_sub], [b for _, b in non_cfp_sub]), 4)
    stats["by_era_optout_rate"] = {
        k: {"missing_non_ol": v[0], "total_non_ol": v[1], "rate": round(v[0] / v[1], 3) if v[1] else 0.0}
        for k, v in stats["by_era_optout_rate"].items()
    }

    diag = {"diagnostics": stats, "variants": variant_results}
    (DATA_DIR / "variants.json").write_text(json.dumps(diag, indent=2) + "\n")
    print("Saved variant results and diagnostics to", DATA_DIR / "variants.json")
    for vname, res in variant_results.items():
        print(
            f"  {vname:<22} | verdict={res['verdict']:<5} | corr={res['corr_with_ats_residual']:+.4f} "
            f"(p={res['perm_p']:.4f}) | ATS={res['ats_acc']:.4f} ({res['ats_n']}) "
            f"| top33%={res['top_tercile_ats_acc']:.4f} | ll_gain={res['logloss_gain']:+.5f}"
        )


def build_current():
    """Compute draft-talent values for the 12 teams in the 2026-27 CFP bracket."""
    tk = json.loads((DATA_DIR / "tankathon_2027_big_board.json").read_text())
    by_ys, _ = load_draft_picks()

    # Teams from src/lib/bracket.ts
    bracket_teams = [
        ("61", 1, "Georgia", "UGA", "SEC"),
        ("254", 2, "Utah", "UTAH", "Big 12"),
        ("87", 3, "Notre Dame", "ND", "Independent"),
        ("154", 4, "Wake Forest", "WAKE", "ACC"),
        ("251", 5, "Texas", "TEX", "SEC"),
        ("2633", 6, "Tennessee", "TENN", "SEC"),
        ("2390", 7, "Miami", "MIA", "ACC"),
        ("252", 8, "BYU", "BYU", "Big 12"),
        ("84", 9, "Indiana", "IU", "Big Ten"),
        ("2641", 10, "Texas Tech", "TTU", "Big 12"),
        ("2294", 11, "Iowa", "IOWA", "Big Ten"),
        ("68", 12, "Boise State", "BSU", "Pac-12"),
    ]

    # Match Tankathon school names to bracket schools
    teams_out = {}
    for tid, seed, school, abbr, conf in bracket_teams:
        prospects = [
            p for p in tk
            if p["school"] == school or (school == "Miami" and p["school"] in ("Miami", "Miami (FL)"))
        ]
        val_2027 = round(sum(pick_value(p["rank"]) for p in prospects), 4)
        pfr_name = map_school(school)
        trail_picks = [p for y in (2024, 2025, 2026) for p in by_ys.get((y, pfr_name), [])]
        trail_val = round(sum(pick_value(p["pick"]) for p in trail_picks), 4)
        teams_out[tid] = {
            "id": tid,
            "seed": seed,
            "name": school,
            "abbr": abbr,
            "conf": conf,
            "draft_value_2027_projected": val_2027,
            "top168_prospects_2027": len(prospects),
            "top_prospects": [
                {"rank": p["rank"], "name": p["name"], "position": p["position"]}
                for p in prospects[:5]
            ],
            "trailing_3yr_draft_value_2024_2026": trail_val,
            "trailing_3yr_draft_picks_2024_2026": len(trail_picks),
        }

    # First-round matchups from src/lib/bracket.ts (feeds[0] is campusHost / HOME, feeds[1] is AWAY)
    r1_slots = [
        ("R1A", "401874295", "252", "84"),    # BYU (home) vs Indiana (away)
        ("R1B", "401874296", "2633", "2294"), # Tennessee (home) vs Iowa (away)
        ("R1C", "401874297", "251", "68"),    # Texas (home) vs Boise State (away)
        ("R1D", "401874298", "2390", "2641"), # Miami (home) vs Texas Tech (away)
    ]

    first_round = []
    for slot_id, espn_id, home_id, away_id in r1_slots:
        h = teams_out[home_id]
        a = teams_out[away_id]
        x = round(h["draft_value_2027_projected"] - a["draft_value_2027_projected"], 4)
        favored = h["name"] if x > 0 else (a["name"] if x < 0 else "Even")
        trail_x = round(h["trailing_3yr_draft_value_2024_2026"] - a["trailing_3yr_draft_value_2024_2026"], 4)
        first_round.append({
            "slot": slot_id,
            "espnId": espn_id,
            "matchup": f"{h['name']} vs {a['name']}",
            "home": {"id": home_id, "name": h["name"], "value": h["draft_value_2027_projected"], "prospects": h["top168_prospects_2027"]},
            "away": {"id": away_id, "name": a["name"], "value": a["draft_value_2027_projected"], "prospects": a["top168_prospects_2027"]},
            "x": x,
            "favors": favored,
            "trailing_3yr_x": trail_x,
            "trailing_3yr_favors": h["name"] if trail_x > 0 else (a["name"] if trail_x < 0 else "Even"),
        })

    current = {
        "season": 2026,
        "generated_from": {
            "projected_2027": "Tankathon 2027 NFL Draft Big Board (top 168 prospects, as of Dec 2026)",
            "trailing_2024_2026": "nflverse draft_picks.csv (2024-2026 NFL Drafts)",
        },
        "feature_definition": "Sum of ln(265 / rank) over a team's top-168 Tankathon 2027 NFL Draft prospects (0 opt-outs assumed for CFP games); x = home - away.",
        "teams": teams_out,
        "first_round": first_round,
    }
    out_path = LENS_DIR / "current.json"
    out_path.write_text(json.dumps(current, indent=2) + "\n")
    print(f"Wrote {out_path}")
    for g in first_round:
        print(f"  {g['slot']} {g['matchup']:<24} | x={g['x']:+7.3f} -> favors {g['favors']} (trailing 3yr x={g['trailing_3yr_x']:+7.3f} -> {g['trailing_3yr_favors']})")


if __name__ == "__main__":
    build_historical()
    build_current()
