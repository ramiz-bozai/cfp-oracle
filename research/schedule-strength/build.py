#!/usr/bin/env python3
"""Build Schedule Strength (schedule-strength) feature.csv and current.json.

Pre-registered primary feature:
    x = SOS_home - SOS_away
where SOS_i is the mean ridge-regularized SRS rating (in points relative to average FBS)
of team i's regular-season opponents played strictly before the bowl/playoff kickoff date.
Positive x means the home team faced a tougher schedule and is favored by the lens.

Also evaluates two secondary diagnostic variants (OWP differential and full SRS differential)
for transparent reporting in README.md without altering the pre-registered primary feature.
"""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent.parent
OUT_DIR = Path(__file__).resolve().parent
DATA_DIR = OUT_DIR / "data"

MARGIN_CAP = 28.0
RIDGE_LAMBDA = 0.5
FBS_MIN_GAMES = 6

# 2026-27 CFP bracket (from src/lib/bracket.ts)
BRACKET_TEAMS = [
    {"id": "61", "seed": 1, "name": "Georgia", "abbr": "UGA", "conf": "SEC"},
    {"id": "254", "seed": 2, "name": "Utah", "abbr": "UTAH", "conf": "Big 12"},
    {"id": "87", "seed": 3, "name": "Notre Dame", "abbr": "ND", "conf": "Independent"},
    {"id": "154", "seed": 4, "name": "Wake Forest", "abbr": "WAKE", "conf": "ACC"},
    {"id": "251", "seed": 5, "name": "Texas", "abbr": "TEX", "conf": "SEC"},
    {"id": "2633", "seed": 6, "name": "Tennessee", "abbr": "TENN", "conf": "SEC"},
    {"id": "2390", "seed": 7, "name": "Miami", "abbr": "MIA", "conf": "ACC"},
    {"id": "252", "seed": 8, "name": "BYU", "abbr": "BYU", "conf": "Big 12"},
    {"id": "84", "seed": 9, "name": "Indiana", "abbr": "IU", "conf": "Big Ten"},
    {"id": "2641", "seed": 10, "name": "Texas Tech", "abbr": "TTU", "conf": "Big 12"},
    {"id": "2294", "seed": 11, "name": "Iowa", "abbr": "IOWA", "conf": "Big Ten"},
    {"id": "68", "seed": 12, "name": "Boise State", "abbr": "BSU", "conf": "Pac-12"},
]

R1_GAMES = [
    {"slot": "R1A", "espnId": "401874295", "kickoff": "2026-12-19T01:00:00Z", "home": "252", "away": "84", "matchup": "BYU vs Indiana"},
    {"slot": "R1B", "espnId": "401874296", "kickoff": "2026-12-19T17:00:00Z", "home": "2633", "away": "2294", "matchup": "Tennessee vs Iowa"},
    {"slot": "R1C", "espnId": "401874297", "kickoff": "2026-12-19T20:30:00Z", "home": "251", "away": "68", "matchup": "Texas vs Boise State"},
    {"slot": "R1D", "espnId": "401874298", "kickoff": "2026-12-20T00:30:00Z", "home": "2390", "away": "2641", "matchup": "Miami vs Texas Tech"},
]


def load_season_games(season: int) -> list[dict]:
    return json.loads((DATA_DIR / f"games_{season}.json").read_text())


def identify_fbs(games: list[dict], prior_fbs: set[str] | None = None, season: int = 0) -> set[str]:
    counts: Counter[str] = Counter()
    for g in games:
        counts[g["homeId"]] += 1
        counts[g["awayId"]] += 1
    fbs = {tid for tid, n in counts.items() if n >= FBS_MIN_GAMES}
    # COVID-shortened 2020 season: some FBS teams played 3-5 games; use strictly prior 2019 FBS list (no lookahead).
    if season == 2020 and prior_fbs:
        fbs |= {tid for tid in counts if tid in prior_fbs}
    return fbs


def fit_srs_and_sos(
    games: list[dict],
    fbs_ids: set[str],
    margin_cap: float = MARGIN_CAP,
    ridge: float = RIDGE_LAMBDA,
) -> tuple[dict[str, float], dict[str, float], dict[str, float], dict[str, float], float]:
    """Fit ridge-regularized SRS and compute per-team SOS, OWP, and raw capped margin.

    Returns:
        srs: team_id -> SRS rating (points relative to average FBS)
        sos: team_id -> mean opponent SRS rating
        owp: team_id -> mean opponent win percentage (excluding games against focal team)
        raw_margin: team_id -> mean uncapped scoring margin
        hfa: estimated home-field advantage (points)
    """
    node_of = lambda tid: tid if tid in fbs_ids else "FCS"
    nodes = sorted({node_of(g["homeId"]) for g in games} | {node_of(g["awayId"]) for g in games})
    idx = {n: i for i, n in enumerate(nodes)}
    p = len(nodes)

    # Normal equations for [team_ratings (p), hfa (1)]
    A = np.zeros((p + 1, p + 1), dtype=np.float64)
    b = np.zeros(p + 1, dtype=np.float64)

    team_games: dict[str, list[tuple[str, float, int]]] = {n: [] for n in nodes}
    wins: Counter[str] = Counter()
    played: Counter[str] = Counter()
    h2h_wins: Counter[tuple[str, str]] = Counter()
    h2h_played: Counter[tuple[str, str]] = Counter()

    for g in games:
        hn = node_of(g["homeId"])
        an = node_of(g["awayId"])
        if hn == an:
            continue
        raw_m = float(g["homeScore"] - g["awayScore"])
        y = max(-margin_cap, min(margin_cap, raw_m))
        hfa_ind = 0.0 if g["neutral"] else 1.0

        hi, ai = idx[hn], idx[an]
        # Row contribution: r_h - r_a + hfa_ind * hfa = y
        A[hi, hi] += 1.0
        A[ai, ai] += 1.0
        A[hi, ai] -= 1.0
        A[ai, hi] -= 1.0
        A[p, p] += hfa_ind * hfa_ind
        A[hi, p] += hfa_ind
        A[p, hi] += hfa_ind
        A[ai, p] -= hfa_ind
        A[p, ai] -= hfa_ind

        b[hi] += y
        b[ai] -= y
        b[p] += hfa_ind * y

        hw = 1 if g["homeScore"] > g["awayScore"] else 0
        aw = 1 if g["awayScore"] > g["homeScore"] else 0
        team_games[hn].append((an, raw_m, hw))
        team_games[an].append((hn, -raw_m, aw))
        wins[hn] += hw
        wins[an] += aw
        played[hn] += 1
        played[an] += 1
        h2h_wins[(hn, an)] += hw
        h2h_wins[(an, hn)] += aw
        h2h_played[(hn, an)] += 1
        h2h_played[(an, hn)] += 1

    # Ridge regularization on team ratings (not on HFA)
    for i in range(p):
        A[i, i] += ridge

    theta = np.linalg.solve(A, b)
    ratings = theta[:p]
    hfa = float(theta[p])

    # Center ratings so average FBS team = 0.0
    fbs_indices = [idx[n] for n in nodes if n != "FCS"]
    fbs_mean = float(np.mean(ratings[fbs_indices])) if fbs_indices else 0.0
    ratings = ratings - fbs_mean

    srs = {n: float(ratings[idx[n]]) for n in nodes}
    sos: dict[str, float] = {}
    owp: dict[str, float] = {}
    raw_margin: dict[str, float] = {}

    for n in nodes:
        gl = team_games[n]
        if not gl:
            continue
        sos[n] = float(np.mean([srs[opp] for opp, _, _ in gl]))
        raw_margin[n] = float(np.mean([m for _, m, _ in gl]))
        opp_wps = []
        for opp, _, _ in gl:
            op_p = played[opp] - h2h_played[(opp, n)]
            op_w = wins[opp] - h2h_wins[(opp, n)]
            if op_p > 0:
                opp_wps.append(op_w / op_p)
        if opp_wps:
            owp[n] = float(np.mean(opp_wps))

    return srs, sos, owp, raw_margin, hfa


def main() -> None:
    history = json.loads((ROOT / "src/data/history.json").read_text())
    season_games = {y: load_season_games(y) for y in range(2014, 2027)}

    # Identify FBS teams per season (using only that season, plus 2019 for 2020)
    fbs_by_season: dict[int, set[str]] = {}
    for y in range(2014, 2027):
        prior_fbs = fbs_by_season.get(y - 1)
        fbs_by_season[y] = identify_fbs(season_games[y], prior_fbs=prior_fbs, season=y)

    # Group history games by (season, kickoff_date) to avoid refitting identical cutoffs
    cache: dict[tuple[int, str], tuple[dict[str, float], dict[str, float], dict[str, float], dict[str, float], float]] = {}

    rows_primary = []
    rows_owp = []
    rows_srs = []

    for g in history:
        y = g["season"]
        cutoff = g["date"]
        key = (y, cutoff)
        if key not in cache:
            prior = [x for x in season_games[y] if x["date"] < cutoff]
            cache[key] = fit_srs_and_sos(prior, fbs_by_season[y])
        srs, sos, owp, _, _ = cache[key]
        hid = g["home"]["id"]
        aid = g["away"]["id"]

        if hid in sos and aid in sos:
            rows_primary.append((g["id"], round(sos[hid] - sos[aid], 6)))
        else:
            rows_primary.append((g["id"], ""))

        if hid in owp and aid in owp:
            rows_owp.append((g["id"], round(owp[hid] - owp[aid], 6)))
        else:
            rows_owp.append((g["id"], ""))

        if hid in srs and aid in srs:
            rows_srs.append((g["id"], round(srs[hid] - srs[aid], 6)))
        else:
            rows_srs.append((g["id"], ""))

    feat_path = OUT_DIR / "feature.csv"
    with feat_path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "x"])
        for gid, x in rows_primary:
            w.writerow([gid, x])
    print(f"Wrote {len(rows_primary)} rows to {feat_path}")

    # Evaluate secondary variants using harness.py without touching feature.csv or results.json
    sys.path.insert(0, str(ROOT / "research"))
    import harness

    def eval_rows(rows: list[tuple[str, float | str]]) -> dict:
        xs = {gid: float(x) for gid, x in rows if x != ""}
        games = [g for g in history if g["spreadClose"] is not None]
        out = []
        for g in games:
            m = g["home"]["score"] - g["away"]["score"]
            out.append({
                "season": g["season"], "id": g["id"], "spread": g["spreadClose"], "margin": m,
                "r": m + g["spreadClose"], "win": 1 if m > 0 else 0, "x": xs.get(g["id"]),
            })
        return harness.run(out)

    print("\n--- Diagnostic comparison (primary vs secondary) ---")
    for label, rows in [
        ("PRIMARY: sos_srs (SOS_home - SOS_away)", rows_primary),
        ("SECONDARY A: owp_diff (OWP_home - OWP_away)", rows_owp),
        ("SECONDARY B: srs_diff (SRS_home - SRS_away)", rows_srs),
    ]:
        res = eval_rows(rows)
        print(f"{label}: verdict={res['verdict']} corr={res['corr_with_ats_residual']} perm_p={res['perm_p']} "
              f"ats={res['ats_acc']} (n={res['ats_n']}, p={res['ats_p']}) top3={res['top_tercile_ats_acc']} "
              f"ll_gain={res['logloss_gain']} flips={res['flips']} flip_wr={res['flip_win_rate']}")

    # Compute 2026-27 bracket current.json (strictly before R1 kickoff 2026-12-19T01:00:00Z)
    cutoff_2026 = "2026-12-19T01:00:00Z"
    prior_2026 = [x for x in season_games[2026] if x["date"] < cutoff_2026]
    srs_26, sos_26, owp_26, raw_26, hfa_26 = fit_srs_and_sos(prior_2026, fbs_by_season[2026])

    # Rank all FBS teams in 2026 by SOS for context
    fbs_sos_ranked = sorted(
        [(tid, sos_26[tid]) for tid in fbs_by_season[2026] if tid in sos_26],
        key=lambda t: -t[1],
    )
    sos_rank_26 = {tid: i + 1 for i, (tid, _) in enumerate(fbs_sos_ranked)}

    seed_data = json.loads((ROOT / "src/data/seed.json").read_text())
    odds_26 = seed_data.get("odds", {})

    teams_out = {}
    for t in BRACKET_TEAMS:
        tid = t["id"]
        t_games = [x for x in prior_2026 if x["homeId"] == tid or x["awayId"] == tid]
        t_wins = sum(
            1 for x in t_games
            if (x["homeId"] == tid and x["homeScore"] > x["awayScore"])
            or (x["awayId"] == tid and x["awayScore"] > x["homeScore"])
        )
        teams_out[tid] = {
            "id": tid,
            "seed": t["seed"],
            "name": t["name"],
            "abbr": t["abbr"],
            "conf": t["conf"],
            "record": f"{t_wins}-{len(t_games) - t_wins}",
            "sos": round(sos_26[tid], 3),
            "sosRankFbs": sos_rank_26.get(tid),
            "srs": round(srs_26[tid], 3),
            "rawMargin": round(raw_26[tid], 3),
            "owp": round(owp_26[tid], 4),
        }

    r1_out = []
    for g in R1_GAMES:
        hid, aid = g["home"], g["away"]
        x = round(sos_26[hid] - sos_26[aid], 3)
        favored_id = hid if x > 0 else aid
        favored_name = teams_out[favored_id]["name"]
        slot_odds = odds_26.get(g["slot"], {})
        r1_out.append({
            "slot": g["slot"],
            "espnId": g["espnId"],
            "matchup": g["matchup"],
            "home": {"id": hid, "name": teams_out[hid]["name"], "sos": teams_out[hid]["sos"], "srs": teams_out[hid]["srs"], "owp": teams_out[hid]["owp"]},
            "away": {"id": aid, "name": teams_out[aid]["name"], "sos": teams_out[aid]["sos"], "srs": teams_out[aid]["srs"], "owp": teams_out[aid]["owp"]},
            "x": x,
            "favors": favored_name,
            "favorsId": favored_id,
            "vegasLine": slot_odds.get("details"),
        })

    current = {
        "lens": "schedule-strength",
        "season": 2026,
        "cutoffUtc": cutoff_2026,
        "feature": "sos_srs (SOS_home - SOS_away, points of mean opponent SRS)",
        "fbsTeamsRated": len(fbs_sos_ranked),
        "estimatedHfa2026": round(hfa_26, 3),
        "fcsRating2026": round(srs_26.get("FCS", 0.0), 3),
        "teams": teams_out,
        "firstRound": r1_out,
    }
    cur_path = OUT_DIR / "current.json"
    cur_path.write_text(json.dumps(current, indent=2) + "\n")
    print(f"\nWrote {cur_path}")
    for r in r1_out:
        print(f"  {r['slot']} {r['matchup']}: home SOS={r['home']['sos']:+.2f}, away SOS={r['away']['sos']:+.2f}, "
              f"x={r['x']:+.3f} -> favors {r['favors']} (Vegas: {r['vegasLine']})")


if __name__ == "__main__":
    main()
