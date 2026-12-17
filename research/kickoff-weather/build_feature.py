#!/usr/bin/env python3
"""Step 3: Build research/kickoff-weather/feature.csv from cached weather & climatology data,
and print diagnostic comparisons for pre-specified secondary variants."""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"

sys.path.insert(0, str(ROOT / "research"))
import harness


def compute_primary(g, gw, clim):
    """Pre-registered Primary Spec (Spec 1): Asymmetric Cold/Wind Shock Differential.
    shock_i = 0 if indoor else max(0, T_dec_i - T_apparent_kickoff)
    x = shock_away - shock_home  (positive favors HOME).
    """
    w = gw[g["id"]]
    if w["indoor"]:
        return 0.0
    th = clim[str(g["home"]["id"])]["dec_temp_mean_f"]
    ta = clim[str(g["away"]["id"])]["dec_temp_mean_f"]
    t_eff = w["apparent_f"]
    shock_h = max(0.0, th - t_eff)
    shock_a = max(0.0, ta - t_eff)
    return round(shock_a - shock_h, 4)


def compute_variants(g, gw, clim):
    w = gw[g["id"]]
    th = clim[str(g["home"]["id"])]["dec_temp_mean_f"]
    ta = clim[str(g["away"]["id"])]["dec_temp_mean_f"]
    t_app = 72.0 if w["indoor"] else w["apparent_f"]
    t_air = 72.0 if w["indoor"] else w["temp_f"]

    # Variant A: Coldness x Climate Diff (0 indoors)
    v_cold_diff = 0.0 if w["indoor"] else round((ta - th) * max(0.0, 65.0 - t_app) / 25.0, 4)

    # Variant B: Symmetric Thermal Mismatch (warm teams also favored in domes/warm bowls)
    v_sym = round(abs(ta - t_app) - abs(th - t_app), 4)

    # Variant C: Raw Air Temp Cold Shock (no wind chill, 0 indoors)
    v_air = 0.0 if w["indoor"] else round(max(0.0, ta - t_air) - max(0.0, th - t_air), 4)

    # Variant D: Outdoor-only primary (indoor left missing/None)
    v_outdoor = None if w["indoor"] else round(max(0.0, ta - t_app) - max(0.0, th - t_app), 4)

    return {
        "variant_A_coldness_x_climate": v_cold_diff,
        "variant_B_symmetric_mismatch": v_sym,
        "variant_C_raw_air_temp_shock": v_air,
        "variant_D_outdoor_only": v_outdoor,
    }


def main():
    games = json.loads((ROOT / "src/data/history.json").read_text())
    gw = json.loads((DATA_DIR / "game_weather.json").read_text())
    clim = json.loads((DATA_DIR / "team_climate_nasa_2004_2013.json").read_text())

    out_csv = HERE / "feature.csv"
    nonzero = 0
    with open(out_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "x"])
        for g in games:
            x = compute_primary(g, gw, clim)
            if x != 0.0:
                nonzero += 1
            w.writerow([g["id"], f"{x:.4f}"])

    print(f"Wrote {out_csv} ({len(games)} games, {nonzero} non-zero, {len(games) - nonzero} zero/neutralized)")

    # Run harness on diagnostic variants (in-memory, never overwriting primary)
    print("\n=== Diagnostic Variants (secondary, not used as primary) ===")
    variant_names = [
        "variant_A_coldness_x_climate",
        "variant_B_symmetric_mismatch",
        "variant_C_raw_air_temp_shock",
        "variant_D_outdoor_only",
    ]
    diag = {}
    for vn in variant_names:
        hgames = []
        for g in games:
            if g["spreadClose"] is None:
                continue
            m = g["home"]["score"] - g["away"]["score"]
            xv = compute_variants(g, gw, clim)[vn]
            hgames.append({
                "season": g["season"], "id": g["id"], "spread": g["spreadClose"],
                "margin": m, "r": m + g["spreadClose"], "win": 1 if m > 0 else 0, "x": xv,
            })
        res = harness.run(hgames)
        diag[vn] = res
        print(
            f"  {vn:<32} | cov={res['coverage']:.3f} r={res['corr_with_ats_residual']:+.4f} "
            f"perm_p={res['perm_p']:.4f} ats={res['ats_acc']} (n={res['ats_n']}) "
            f"top3={res['top_tercile_ats_acc']} ll_gain={res['logloss_gain']:+.5f} verdict={res['verdict']}"
        )

    (DATA_DIR / "diagnostics.json").write_text(json.dumps(diag, indent=2) + "\n")


if __name__ == "__main__":
    main()
