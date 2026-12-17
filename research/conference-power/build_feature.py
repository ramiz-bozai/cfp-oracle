#!/usr/bin/env python3
"""Build conference-power feature.csv (primary pre-registered specification),
evaluate secondary variants transparently, and compute current.json for 2026-27 CFP bracket.
"""
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
LENS_DIR = Path(__file__).resolve().parent
DATA_DIR = LENS_DIR / "data"

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "research"))
import harness  # noqa: E402

PRIOR_GAMES = 10.0  # Beta(5, 5) shrinkage toward 0.50 (or 10 pseudo-games at 0.0 pts)


def is_power(conf_name: str, team_id: str, season: int) -> int:
    if conf_name in ("SEC", "Big Ten", "ACC", "Big 12"):
        return 1
    if conf_name == "Pac-12" and season <= 2023:
        return 1
    if str(team_id) == "87":  # Notre Dame
        return 1
    return 0


def load_inputs():
    history = json.loads((ROOT / "src/data/history.json").read_text())
    confs = json.loads((DATA_DIR / "conferences_by_season.json").read_text())
    return history, confs


def get_conf(confs: dict, season: int, team_id: str) -> str | None:
    entry = confs.get(str(season), {}).get(str(team_id))
    return entry["conf_name"] if entry else None


def build_trailing_conf_ats(history, confs, window_seasons: int | None = None):
    """Primary spec (window_seasons=None) or trailing-N-season variant.
    Returns dict {game_id: x or None} and per-season conference table.
    """
    # Collect per-season inter-conference bowl ATS results
    # season -> conf -> list of (covered: bool, residual: float)
    season_conf_res = defaultdict(lambda: defaultdict(list))
    for g in history:
        if g.get("spreadClose") is None:
            continue
        s = g["season"]
        hc = get_conf(confs, s, g["home"]["id"])
        ac = get_conf(confs, s, g["away"]["id"])
        if not hc or not ac or hc == ac:
            continue
        margin = g["home"]["score"] - g["away"]["score"]
        r = margin + g["spreadClose"]  # > 0 means home covered
        if r == 0:
            continue
        season_conf_res[s][hc].append((r > 0, r))
        season_conf_res[s][ac].append((r < 0, -r))

    def conf_rate_before(conf: str, target_season: int) -> tuple[float, int, int]:
        covers = 0
        total = 0
        for s, cmap in season_conf_res.items():
            if s >= target_season:
                continue
            if window_seasons is not None and s < target_season - window_seasons:
                continue
            for cov, _ in cmap.get(conf, []):
                total += 1
                if cov:
                    covers += 1
        shrunk = (covers + PRIOR_GAMES * 0.5) / (total + PRIOR_GAMES)
        return shrunk, covers, total

    xs = {}
    for g in history:
        s = g["season"]
        hc = get_conf(confs, s, g["home"]["id"])
        ac = get_conf(confs, s, g["away"]["id"])
        if s <= 2014 or not hc or not ac:
            xs[g["id"]] = None
            continue
        hr, _, _ = conf_rate_before(hc, s)
        ar, _, _ = conf_rate_before(ac, s)
        xs[g["id"]] = round(hr - ar, 6)

    return xs, conf_rate_before


def build_trailing_conf_margin(history, confs):
    """Secondary variant: expanding prior-seasons shrunk mean ATS residual (points)."""
    season_conf_res = defaultdict(lambda: defaultdict(list))
    for g in history:
        if g.get("spreadClose") is None:
            continue
        s = g["season"]
        hc = get_conf(confs, s, g["home"]["id"])
        ac = get_conf(confs, s, g["away"]["id"])
        if not hc or not ac or hc == ac:
            continue
        margin = g["home"]["score"] - g["away"]["score"]
        r = margin + g["spreadClose"]
        season_conf_res[s][hc].append(r)
        season_conf_res[s][ac].append(-r)

    def conf_mean_before(conf: str, target_season: int) -> float:
        vals = []
        for s, cmap in season_conf_res.items():
            if s < target_season:
                vals.extend(cmap.get(conf, []))
        return sum(vals) / (len(vals) + PRIOR_GAMES)

    xs = {}
    for g in history:
        s = g["season"]
        hc = get_conf(confs, s, g["home"]["id"])
        ac = get_conf(confs, s, g["away"]["id"])
        if s <= 2014 or not hc or not ac:
            xs[g["id"]] = None
            continue
        xs[g["id"]] = round(conf_mean_before(hc, s) - conf_mean_before(ac, s), 6)
    return xs


def build_p4_vs_g5(history, confs):
    """Secondary variant: Power-conference vs Group-of-5 tier indicator in {-1, 0, +1}."""
    xs = {}
    for g in history:
        s = g["season"]
        hc = get_conf(confs, s, g["home"]["id"])
        ac = get_conf(confs, s, g["away"]["id"])
        if not hc or not ac:
            xs[g["id"]] = None
            continue
        hp = is_power(hc, g["home"]["id"], s)
        ap = is_power(ac, g["away"]["id"], s)
        xs[g["id"]] = float(hp - ap)
    return xs


def write_feature_csv(history, xs, path: Path):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "x"])
        for g in history:
            v = xs.get(g["id"])
            w.writerow([g["id"], "" if v is None else f"{v:.6f}"])


def eval_variant(history, xs):
    games = []
    for g in history:
        if g.get("spreadClose") is None:
            continue
        m = g["home"]["score"] - g["away"]["score"]
        games.append({
            "season": g["season"],
            "id": g["id"],
            "spread": g["spreadClose"],
            "margin": m,
            "r": m + g["spreadClose"],
            "win": 1 if m > 0 else 0,
            "x": xs.get(g["id"]),
        })
    return harness.run(games)


def main():
    history, confs = load_inputs()

    # 1. Primary pre-registered feature: expanding prior-season conference bowl ATS cover rate
    primary_xs, conf_rate_before = build_trailing_conf_ats(history, confs, window_seasons=None)
    feature_csv = LENS_DIR / "feature.csv"
    write_feature_csv(history, primary_xs, feature_csv)
    print(f"Wrote {feature_csv} ({sum(1 for v in primary_xs.values() if v is not None)}/{len(history)} non-null)")

    # 2. Evaluate all variants for transparent reporting
    variants = {
        "primary_trailing_conf_ats": primary_xs,
        "p4_vs_g5_tier": build_p4_vs_g5(history, confs),
        "trailing_3yr_conf_ats": build_trailing_conf_ats(history, confs, window_seasons=3)[0],
        "trailing_conf_ats_margin": build_trailing_conf_margin(history, confs),
    }
    variant_results = {}
    for name, xs in variants.items():
        res = eval_variant(history, xs)
        variant_results[name] = res
        print(
            f"\n[{name}] verdict={res['verdict']} cov={res['coverage']} "
            f"corr={res['corr_with_ats_residual']} perm_p={res['perm_p']} "
            f"ats={res['ats_acc']} (n={res['ats_n']}, p={res['ats_p']}) "
            f"top3={res['top_tercile_ats_acc']} ll_gain={res['logloss_gain']} "
            f"flips={res['flips']} ({res['flip_win_rate']})"
        )

    (DATA_DIR / "variants_summary.json").write_text(json.dumps(variant_results, indent=2) + "\n")

    # Also compute conference bowl ATS standings entering 2026 (all 2014-2025 bowl games)
    all_confs = sorted({
        v["conf_name"] for s in range(2014, 2027) for v in confs[str(s)].values()
    })
    conf_table_2026 = {}
    print("\n=== Conference Bowl ATS Entering 2026 (2014-2025 inter-conference non-push games) ===")
    for c in all_confs:
        shrunk, cov, tot = conf_rate_before(c, 2026)
        raw = cov / tot if tot else None
        conf_table_2026[c] = {
            "covers": cov,
            "games": tot,
            "raw_ats_rate": round(raw, 4) if raw is not None else None,
            "shrunk_ats_rate": round(shrunk, 4),
        }
        print(f"  {c:15s}: {cov:3d}/{tot:3d} ({(raw or 0):.3f} raw, {shrunk:.4f} shrunk)")

    # 3. Build current.json for the 12 teams in 2026-27 CFP bracket
    # Bracket teams from src/lib/bracket.ts
    bracket_teams = [
        ("61", 1, "Georgia", "UGA", "SEC"),
        ("254", 2, "Utah", "UTAH", "Big 12"),
        ("87", 3, "Notre Dame", "ND", "FBS Indep."),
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
    teams_out = {}
    for tid, seed, name, abbr, expected_conf in bracket_teams:
        espn_conf = get_conf(confs, 2026, tid) or expected_conf
        shrunk, cov, tot = conf_rate_before(espn_conf, 2026)
        teams_out[tid] = {
            "id": tid,
            "seed": seed,
            "name": name,
            "abbr": abbr,
            "conf_2026": espn_conf,
            "is_power_2026": bool(is_power(espn_conf, tid, 2026)),
            "conf_prior_bowl_ats_covers": cov,
            "conf_prior_bowl_ats_games": tot,
            "conf_prior_bowl_ats_raw": round(cov / tot, 4) if tot else None,
            "conf_prior_bowl_ats_shrunk": round(shrunk, 4),
        }

    # First-round matchups (home is campusHost = higher seed, feeds[0])
    r1_games = [
        ("R1A", "401874295", "252", "84"),   # BYU (home) vs Indiana (away)
        ("R1B", "401874296", "2633", "2294"), # Tennessee (home) vs Iowa (away)
        ("R1C", "401874297", "251", "68"),   # Texas (home) vs Boise State (away)
        ("R1D", "401874298", "2390", "2641"), # Miami (home) vs Texas Tech (away)
    ]
    first_round_out = []
    # Also determine the sign of the OLS slope on all observed 2015-2025 games so we know
    # whether positive x historically predicted home covering or fading!
    obs_pairs = []
    for g in history:
        if g.get("spreadClose") is None:
            continue
        x = primary_xs.get(g["id"])
        if x is not None:
            r = (g["home"]["score"] - g["away"]["score"]) + g["spreadClose"]
            obs_pairs.append((x, r))
    mx = sum(x for x, _ in obs_pairs) / len(obs_pairs)
    mr = sum(r for _, r in obs_pairs) / len(obs_pairs)
    slope = sum((x - mx) * (r - mr) for x, r in obs_pairs) / sum((x - mx) ** 2 for x, _ in obs_pairs)
    print(f"\nFull-sample OLS slope (r ~ x): {slope:.4f}")

    for slot_id, espn_id, home_id, away_id in r1_games:
        ht = teams_out[home_id]
        at = teams_out[away_id]
        x = round(ht["conf_prior_bowl_ats_shrunk"] - at["conf_prior_bowl_ats_shrunk"], 6)
        p4_diff = int(ht["is_power_2026"]) - int(at["is_power_2026"])
        # Raw feature direction: x > 0 means home's conference has stronger trailing bowl ATS
        raw_favors = ht["name"] if x > 0 else (at["name"] if x < 0 else "Even")
        # Fitted model direction: sign(slope * x)
        fitted_r_hat = round(slope * (x - mx), 4)
        model_favors = ht["name"] if fitted_r_hat > 0 else (at["name"] if fitted_r_hat < 0 else "Even")
        first_round_out.append({
            "slot": slot_id,
            "espnId": espn_id,
            "home": {"id": home_id, "name": ht["name"], "conf": ht["conf_2026"], "value": ht["conf_prior_bowl_ats_shrunk"]},
            "away": {"id": away_id, "name": at["name"], "conf": at["conf_2026"], "value": at["conf_prior_bowl_ats_shrunk"]},
            "x": x,
            "p4_vs_g5_diff": p4_diff,
            "feature_favors": raw_favors,
            "fitted_ats_direction_favors": model_favors,
            "note": (
                f"{ht['name']} ({ht['conf_2026']} {ht['conf_prior_bowl_ats_shrunk']:.3f}) vs "
                f"{at['name']} ({at['conf_2026']} {at['conf_prior_bowl_ats_shrunk']:.3f}); x={x:+.4f}"
            ),
        })

    current = {
        "lens": "conference-power",
        "feature_definition": (
            "Difference in expanding prior-season (2014-2025) inter-conference bowl ATS cover rate "
            "with Beta(5,5) shrinkage toward 0.50: shrunk_rate(home_conf) - shrunk_rate(away_conf)."
        ),
        "full_sample_ols_slope": round(slope, 4),
        "conference_table_entering_2026": conf_table_2026,
        "teams": teams_out,
        "first_round": first_round_out,
    }
    (LENS_DIR / "current.json").write_text(json.dumps(current, indent=2) + "\n")
    print(f"\nWrote {LENS_DIR / 'current.json'}")


if __name__ == "__main__":
    main()
