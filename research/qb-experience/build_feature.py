#!/usr/bin/env python3
"""Build research/qb-experience/feature.csv from cached ESPN QB data and evaluate
the pre-registered primary feature plus secondary robustness variants.

Pre-registered primary feature:
  x = log(1 + home_career_starts) - log(1 + away_career_starts)

where `career_starts` is the number of college games strictly prior to bowl kickoff
(gameDate < bowl_date and eventId != bowl_id) in which the starting QB recorded
passingAttempts >= 10 or (passingAttempts + rushingAttempts) >= 15.

Positive x favors the HOME team.
"""
import csv
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"

sys.path.insert(0, str(ROOT / "research"))
import harness  # noqa: E402


def norm_date(s):
    """Normalize ISO timestamp string to comparable UTC prefix YYYY-MM-DDTHH:MM."""
    if not s:
        return ""
    return s[:16]


def compute_qb_exp(aid, bowl_id, bowl_date, gamelogs):
    rec = gamelogs.get(str(aid))
    if not rec or not rec.get("games"):
        return None
    bdate = norm_date(bowl_date)
    bid = str(bowl_id)

    prior_games = [
        g for g in rec["games"]
        if str(g["eventId"]) != bid and norm_date(g.get("gameDate", "")) < bdate
    ]
    starts = sum(1 for g in prior_games if g["att"] >= 10 or (g["att"] + g["car"]) >= 15)
    gp = len(prior_games)
    att = sum(g["att"] for g in prior_games)
    seasons = len({g["season"] for g in prior_games})
    return {
        "starts": starts,
        "gp": gp,
        "att": att,
        "seasons": seasons,
    }


def main():
    history = json.loads((ROOT / "src/data/history.json").read_text())
    games_qbs = json.loads((DATA_DIR / "games_qbs.json").read_text())
    gamelogs = json.loads((DATA_DIR / "athletes_gamelogs.json").read_text())

    rows = []
    variants = {
        "primary_log1p_starts": {},
        "raw_starts_diff": {},
        "log1p_career_att": {},
        "log1p_career_gp": {},
        "career_seasons_diff": {},
    }

    missing_reasons = {"no_qb": 0, "no_gamelog": 0}
    stats_summary = []

    for g in history:
        gid = str(g["id"])
        rec = games_qbs.get(gid, {})
        hq = rec.get("home_qb")
        aq = rec.get("away_qb")
        if not hq or not aq:
            missing_reasons["no_qb"] += 1
            rows.append((gid, ""))
            continue

        he = compute_qb_exp(hq["id"], gid, g["date"], gamelogs)
        ae = compute_qb_exp(aq["id"], gid, g["date"], gamelogs)
        if he is None or ae is None:
            missing_reasons["no_gamelog"] += 1
            rows.append((gid, ""))
            continue

        x_primary = math.log1p(he["starts"]) - math.log1p(ae["starts"])
        rows.append((gid, f"{x_primary:.6f}"))

        variants["primary_log1p_starts"][gid] = x_primary
        variants["raw_starts_diff"][gid] = float(he["starts"] - ae["starts"])
        variants["log1p_career_att"][gid] = math.log1p(he["att"]) - math.log1p(ae["att"])
        variants["log1p_career_gp"][gid] = math.log1p(he["gp"]) - math.log1p(ae["gp"])
        variants["career_seasons_diff"][gid] = float(he["seasons"] - ae["seasons"])

        stats_summary.append((he["starts"], ae["starts"], x_primary))

    out_csv = HERE / "feature.csv"
    with open(out_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "x"])
        w.writerows(rows)

    n_valid = len(stats_summary)
    print(f"Wrote {out_csv}: {n_valid}/{len(history)} valid ({n_valid/len(history):.1%}), missing={missing_reasons}")

    all_starts = [s for h, a, _ in stats_summary for s in (h, a)]
    xs = [x for _, _, x in stats_summary]
    print(
        f"QB prior starts: mean={sum(all_starts)/len(all_starts):.2f}, "
        f"median={sorted(all_starts)[len(all_starts)//2]}, "
        f"min={min(all_starts)}, max={max(all_starts)}, "
        f"<=3 starts: {sum(1 for s in all_starts if s <= 3)} ({sum(1 for s in all_starts if s <= 3)/len(all_starts):.1%})"
    )
    mean_x = sum(xs) / len(xs)
    sd_x = math.sqrt(sum((v - mean_x) ** 2 for v in xs) / len(xs))
    print(f"Feature x (log1p starts diff): mean={mean_x:.4f}, sd={sd_x:.4f}, min={min(xs):.4f}, max={max(xs):.4f}")

    # Evaluate all variants via harness.run (in-memory) for transparent reporting in README
    print("\nVariant comparison (harness.run):")
    base_games = [g for g in history if g["spreadClose"] is not None]
    variant_results = {}
    for name, xmap in variants.items():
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
                "x": xmap.get(g["id"]),
            })
        res = harness.run(g_in)
        variant_results[name] = res
        print(
            f"  {name:22s} | verdict={res['verdict']:4s} | corr={res['corr_with_ats_residual']:+.4f} "
            f"| perm_p={res['perm_p']:.4f} | ats={res['ats_acc']:.4f} (n={res['ats_n']}, p={res['ats_p']:.4f}) "
            f"| top3={res['top_tercile_ats_acc']:.4f} | ll_gain={res['logloss_gain']:+.5f} "
            f"| flips={res['flips']} ({res['flip_win_rate']})"
        )

    (DATA_DIR / "variants_summary.json").write_text(json.dumps(variant_results, indent=2) + "\n")


if __name__ == "__main__":
    main()
