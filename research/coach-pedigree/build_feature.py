#!/usr/bin/env python3
"""Build research/coach-pedigree/feature.csv from cached Wikipedia bowl/coach data.

Pre-registered primary feature (positive favors HOME team):
    x = p_hat(home_coach) - p_hat(away_coach)
where
    p_hat = (W + 0.5*T + 3) / (W + L + T + 6)
is the Empirical Bayes (Beta(3,3) prior centered at 0.500) career FBS bowl/CFP win rate
computed strictly BEFORE the game's kickoff (prior seasons from Wikipedia CFB Yearly Record
tables + strictly earlier same-season CFP games from history.json; zero lookahead).
"""
import csv
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
LENS_DIR = Path(__file__).resolve().parent
DATA_DIR = LENS_DIR / "data"

PRIOR_ALPHA = 3.0


def eb_win_rate(w, l, t=0, alpha=PRIOR_ALPHA):
    return (w + 0.5 * t + alpha) / (w + l + t + 2.0 * alpha)


def pre_game_record(canon, season, date_iso, coach_histories, same_season_played):
    """Return (W, L, T) strictly prior to (season, date_iso)."""
    w = l = t = 0
    for s_str, entries in coach_histories.get(canon, {}).items():
        if int(s_str) < season:
            for e in entries:
                if e["outcome"] == "W":
                    w += 1
                elif e["outcome"] == "L":
                    l += 1
                elif e["outcome"] == "T":
                    t += 1
    for prev_date, outcome in same_season_played.get((canon, season), []):
        if prev_date < date_iso:
            if outcome == "W":
                w += 1
            elif outcome == "L":
                l += 1
            elif outcome == "T":
                t += 1
    return w, l, t


def main():
    history = json.loads((ROOT / "src/data/history.json").read_text())
    matched = json.loads((DATA_DIR / "matched_games.json").read_text())
    redir = json.loads((DATA_DIR / "coach_redirect_map.json").read_text())
    coach_histories = json.loads((DATA_DIR / "coach_histories.json").read_text())

    # Index all played games in matched_games by (canon_coach, season) -> [(date, W/L)]
    same_season_played = {}
    for g in history:
        gid = g["id"]
        if gid not in matched:
            continue
        hs, as_ = g["home"]["score"], g["away"]["score"]
        if hs == as_:
            continue
        m = matched[gid]
        hc = redir.get(m["home_coach"]["wiki"] or m["home_coach"]["name"], m["home_coach"]["name"])
        ac = redir.get(m["away_coach"]["wiki"] or m["away_coach"]["name"], m["away_coach"]["name"])
        same_season_played.setdefault((hc, g["season"]), []).append((g["date"], "W" if hs > as_ else "L"))
        same_season_played.setdefault((ac, g["season"]), []).append((g["date"], "W" if as_ > hs else "L"))

    rows = []
    # Also store secondary diagnostic features for transparent README reporting
    diag_variants = {
        "primary_eb_beta3": {},
        "net_wins_diff": {},
        "log_games_exp_diff": {},
        "interim_indicator": {},
    }
    detailed = []

    for g in history:
        gid = g["id"]
        if gid not in matched:
            rows.append((gid, ""))
            continue
        m = matched[gid]
        hc = redir.get(m["home_coach"]["wiki"] or m["home_coach"]["name"], m["home_coach"]["name"])
        ac = redir.get(m["away_coach"]["wiki"] or m["away_coach"]["name"], m["away_coach"]["name"])

        hw, hl, ht = pre_game_record(hc, g["season"], g["date"], coach_histories, same_season_played)
        aw, al, at = pre_game_record(ac, g["season"], g["date"], coach_histories, same_season_played)

        hp = eb_win_rate(hw, hl, ht)
        ap = eb_win_rate(aw, al, at)
        x = hp - ap

        rows.append((gid, f"{x:.6f}"))
        diag_variants["primary_eb_beta3"][gid] = x
        diag_variants["net_wins_diff"][gid] = float((hw - hl) - (aw - al))
        diag_variants["log_games_exp_diff"][gid] = math.log(1 + hw + hl + ht) - math.log(1 + aw + al + at)
        diag_variants["interim_indicator"][gid] = float(
            (1 if m["away_coach"]["interim"] else 0) - (1 if m["home_coach"]["interim"] else 0)
        )
        detailed.append(
            {
                "id": gid,
                "season": g["season"],
                "home": g["home"]["name"],
                "away": g["away"]["name"],
                "home_coach": hc,
                "home_pre_wl": f"{hw}-{hl}-{ht}",
                "home_interim": m["home_coach"]["interim"],
                "away_coach": ac,
                "away_pre_wl": f"{aw}-{al}-{at}",
                "away_interim": m["away_coach"]["interim"],
                "x": round(x, 6),
            }
        )

    csv_path = LENS_DIR / "feature.csv"
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "x"])
        w.writerows(rows)

    (DATA_DIR / "game_features_detail.json").write_text(json.dumps(detailed, indent=1))
    print(f"Wrote {csv_path} ({sum(1 for _, v in rows if v != '')}/{len(rows)} populated).")

    # Run harness diagnostics on all pre-registered variants for README reporting
    sys.path.insert(0, str(ROOT / "research"))
    import harness

    diag_results = {}
    for vname, xs_map in diag_variants.items():
        games_v = []
        for g in history:
            if g["spreadClose"] is None:
                continue
            margin = g["home"]["score"] - g["away"]["score"]
            games_v.append(
                {
                    "season": g["season"],
                    "id": g["id"],
                    "spread": g["spreadClose"],
                    "margin": margin,
                    "r": margin + g["spreadClose"],
                    "win": 1 if margin > 0 else 0,
                    "x": xs_map.get(g["id"]),
                }
            )
        diag_results[vname] = harness.run(games_v)
    (DATA_DIR / "variant_diagnostics.json").write_text(json.dumps(diag_results, indent=2) + "\n")
    print("\nVariant diagnostics:")
    for vname, res in diag_results.items():
        print(
            f"  {vname:22s}: verdict={res['verdict']:8s} corr={res['corr_with_ats_residual']:+.4f} "
            f"perm_p={res['perm_p']:.4f} ats={res['ats_acc']} ({res['ats_n']}) "
            f"top3={res['top_tercile_ats_acc']} ll_gain={res['logloss_gain']:+.5f}"
        )


if __name__ == "__main__":
    main()
