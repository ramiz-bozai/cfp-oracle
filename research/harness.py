#!/usr/bin/env python3
"""Standard backtest for a candidate lens on the 487 bowl/playoff games in src/data/history.json.

Input: a CSV with columns `id,x` where `id` is the history.json game id and `x` is the
feature signed so that POSITIVE favors the HOME team (blank = missing).

Usage: python3 research/harness.py research/<slug>/feature.csv [--out research/<slug>/results.json]

Conventions: spreadClose is the home team's closing spread (negative = home favored).
ATS residual r = (home score - away score) + spreadClose; r > 0 means home covered.
Every fitted number is leave-one-season-out (each season predicted by a model fit on the others).
"""
import csv, json, math, random, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BREAKEVEN = 0.5238


def load(csv_path):
    games = [g for g in json.loads((ROOT / "src/data/history.json").read_text()) if g["spreadClose"] is not None
             and (g["home"]["score"], g["away"]["score"]) != (0, 0)]  # 0-0 placeholders are canceled bowls
    xs = {}
    with open(csv_path) as f:
        for row in csv.DictReader(f):
            v = (row.get("x") or "").strip()
            if v:
                xs[str(row["id"]).strip()] = float(v)
    out = []
    for g in games:
        m = g["home"]["score"] - g["away"]["score"]
        out.append({"season": g["season"], "id": g["id"], "spread": g["spreadClose"], "margin": m,
                    "r": m + g["spreadClose"], "win": 1 if m > 0 else 0, "x": xs.get(g["id"])})
    return out


def mean(v):
    return sum(v) / len(v) if v else 0.0


def pearson(a, b):
    ma, mb = mean(a), mean(b)
    sa = math.sqrt(sum((x - ma) ** 2 for x in a)); sb = math.sqrt(sum((y - mb) ** 2 for y in b))
    return 0.0 if sa == 0 or sb == 0 else sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb)


def binom_p(k, n):
    """One-sided P(X >= k) for X ~ Binomial(n, 0.5)."""
    if n == 0:
        return 1.0
    return sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n


def logit_fit(X, y, iters=50, l2=1e-4):
    k = len(X[0]); w = [0.0] * k
    for _ in range(iters):
        g = [0.0] * k; H = [[0.0] * k for _ in range(k)]
        for xi, yi in zip(X, y):
            z = sum(a * b for a, b in zip(w, xi)); p = 1 / (1 + math.exp(-max(-30, min(30, z))))
            for i in range(k):
                g[i] += (yi - p) * xi[i]
                for j in range(k):
                    H[i][j] += p * (1 - p) * xi[i] * xi[j]
        for i in range(k):
            g[i] -= l2 * w[i]; H[i][i] += l2
        step = solve(H, g)
        w = [a + b for a, b in zip(w, step)]
        if max(abs(s) for s in step) < 1e-9:
            break
    return w


def solve(A, b):
    n = len(b); M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(M[r][c])); M[c], M[p] = M[p], M[c]
        if abs(M[c][c]) < 1e-12:
            return [0.0] * n
        for r in range(n):
            if r != c:
                f = M[r][c] / M[c][c]
                M[r] = [a - f * bb for a, bb in zip(M[r], M[c])]
    return [M[i][n] / M[i][i] for i in range(n)]


def sig(z):
    return 1 / (1 + math.exp(-max(-30, min(30, z))))


def run(games):
    obs = [g for g in games if g["x"] is not None]
    coverage = len(obs) / len(games)
    seasons = sorted({g["season"] for g in games})

    # 1. Univariate: does x predict the ATS residual? Permutation p-value (two-sided).
    xs = [g["x"] for g in obs]; rs = [g["r"] for g in obs]
    corr = pearson(xs, rs)
    rng = random.Random(7); hits = 0; N = 4000
    for _ in range(N):
        sh = rs[:]; rng.shuffle(sh)
        if abs(pearson(xs, sh)) >= abs(corr):
            hits += 1
    perm_p = (hits + 1) / (N + 1)

    # 2. Leave-one-season-out ATS and SU.
    ats = []  # (r_hat, r)
    su = []   # (p_model, p_base, win, spread)
    for s in seasons:
        train = [g for g in games if g["season"] != s]; test = [g for g in games if g["season"] == s]
        tobs = [g for g in train if g["x"] is not None]
        mx = mean([g["x"] for g in tobs]) if tobs else 0.0
        sd = math.sqrt(mean([(g["x"] - mx) ** 2 for g in tobs])) or 1.0
        z = lambda g: ((g["x"] if g["x"] is not None else mx) - mx) / sd
        # OLS r ~ a + b z
        zz = [z(g) for g in train]; rr = [g["r"] for g in train]
        mz, mr = mean(zz), mean(rr)
        vz = sum((a - mz) ** 2 for a in zz)
        b = sum((a - mz) * (c - mr) for a, c in zip(zz, rr)) / vz if vz else 0.0
        # Only the feature's slope is used to pick sides; the intercept (home/away bias) is ignored.
        for g in test:
            ats.append((b * (z(g) - mz), g["r"]))
        wm = logit_fit([[1.0, -g["spread"], z(g)] for g in train], [g["win"] for g in train])
        wb = logit_fit([[1.0, -g["spread"]] for g in train], [g["win"] for g in train])
        for g in test:
            su.append((sig(wm[0] - wm[1] * g["spread"] + wm[2] * z(g)), sig(wb[0] - wb[1] * g["spread"]), g["win"], g["spread"]))

    picks = [(rh, r) for rh, r in ats if rh != 0 and r != 0]
    won = sum(1 for rh, r in picks if (rh > 0) == (r > 0))
    ranked = sorted(picks, key=lambda t: -abs(t[0])); top = ranked[: len(ranked) // 3]
    top_won = sum(1 for rh, r in top if (rh > 0) == (r > 0))

    ll = lambda i: -mean([math.log(max(1e-9, t[i] if t[2] else 1 - t[i])) for t in su])
    acc = lambda i: mean([1.0 if (t[i] >= 0.5) == bool(t[2]) else 0.0 for t in su])
    flips = [t for t in su if (t[0] >= 0.5) != (t[1] >= 0.5)]
    flip_won = sum(1 for t in flips if (t[0] >= 0.5) == bool(t[2]))
    vegas_fav = [t for t in su if t[3] != 0]
    vegas_acc = mean([1.0 if (t[3] < 0) == bool(t[2]) else 0.0 for t in vegas_fav])

    res = {
        "n_games": len(games), "coverage": round(coverage, 3),
        "corr_with_ats_residual": round(corr, 4), "perm_p": round(perm_p, 4),
        "ats_n": len(picks), "ats_acc": round(won / len(picks), 4) if picks else None, "ats_p": round(binom_p(won, len(picks)), 4),
        "top_tercile_n": len(top), "top_tercile_ats_acc": round(top_won / len(top), 4) if top else None, "top_tercile_p": round(binom_p(top_won, len(top)), 4),
        "su_acc_model": round(acc(0), 4), "su_acc_spread_only": round(acc(1), 4), "su_acc_vegas_favorite": round(vegas_acc, 4),
        "logloss_model": round(ll(0), 5), "logloss_spread_only": round(ll(1), 5),
        "flips": len(flips), "flip_win_rate": round(flip_won / len(flips), 4) if flips else None,
    }
    res["logloss_gain"] = round(res["logloss_spread_only"] - res["logloss_model"], 5)
    if coverage < 0.6:
        v = "insufficient-data"
    elif (res["ats_acc"] or 0) >= BREAKEVEN and res["ats_p"] < 0.10 and perm_p < 0.05:
        v = "edge"
    elif perm_p < 0.10 or res["logloss_gain"] > 0.003:
        v = "weak"
    else:
        v = "none"
    res["verdict"] = v
    return res


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    res = run(load(sys.argv[1]))
    print(json.dumps(res, indent=2))
    if "--out" in sys.argv:
        Path(sys.argv[sys.argv.index("--out") + 1]).write_text(json.dumps(res, indent=2) + "\n")
