# Conference Power (`conference-power`)

**Verdict:** `none`

## Hypothesis

The closing bowl/playoff spread misprices either (1) conferences with stronger recent bowl ATS track records, or (2) Power-conference (P4/P5) vs. Group-of-5 (G5/G6) matchups.

## Data Sources

- **Historical conference memberships (2014–2026):** ESPN College Football Standings API (`https://site.api.espn.com/apis/v2/sports/football/college-football/standings?season=<year>`), cached verbatim as gzipped JSON in `data/standings_2014.json.gz` through `data/standings_2026.json.gz` and indexed in `data/conferences_by_season.json` by `fetch_data.py`. This preserves historical conference realignment (e.g., Texas in Big 12 through 2023 and SEC from 2024; BYU Independent through 2022 and Big 12 from 2023; Boise State Mountain West through 2025 and rebuilt Pac-12 in 2026).
- **Bowl/playoff outcomes and closing lines:** `src/data/history.json` (487 games, 2014–2025).
- **Current 2026–27 CFP bracket:** `src/lib/bracket.ts`.

## Coverage

- **Conference mapping:** 486 / 487 games (99.8%). The sole unmapped game is the 2023 Cricket Celebration Bowl (`401551470`, Florida A&M vs. Howard), an FCS-vs-FCS matchup outside FBS standings.
- **Primary feature (`feature.csv`):** 447 / 487 games (**91.8%**). Season 2014 (39 games) is left blank because no prior bowl seasons exist in `history.json`, plus the 1 FCS game in 2023. Zero lookahead: every game in season $s$ uses only bowl outcomes from seasons strictly prior to $s$.

## Feature Definition

### Primary Specification (Pre-Registered)

For each game in season $s \ge 2015$ with FBS conference mappings for both teams, compute each conference's expanding prior-season inter-conference bowl ATS cover rate over seasons $2014 \le t < s$ (excluding pushes and same-conference matchups), shrunk toward 0.50 with a Beta(5, 5) prior ($m = 10$ pseudo-games):

$$\text{ATS\_rate}(c, < s) = \frac{\text{covers}(c, < s) + 5}{\text{non\_push\_games}(c, < s) + 10}$$

$$x = \text{ATS\_rate}(\text{home\_conf}, < s) - \text{ATS\_rate}(\text{away\_conf}, < s)$$

Positive $x$ favors the home team (home conference has a stronger prior-season bowl ATS record). This was chosen as primary over the binary P4-vs-G5 indicator because it provides a continuous signal across all inter-conference bowl games (477/487), whereas only 88/487 games (18%) are P4/P5-vs-G5 matchups.

### Secondary Variants Tested (Reported Transparently)

1. **`p4_vs_g5_tier`:** $x = \mathbb{I}[\text{Power}(\text{home}, s)] - \mathbb{I}[\text{Power}(\text{away}, s)] \in \{-1, 0, +1\}$, where Power = SEC, Big Ten, ACC, Big 12, Pac-12 (through 2023), and Notre Dame. Coverage 99.8%.
2. **`trailing_3yr_conf_ats`:** Same as primary, restricted to the 3 most recent prior seasons ($s - 3 \le t < s$).
3. **`trailing_conf_ats_margin`:** Expanding prior-season mean ATS point residual (shrunk with 10 pseudo-games at 0.0 pts) instead of binary cover rate.

## Backtest Results (`research/harness.py`)

### Primary Specification (`results.json`)

| Metric | Value |
|---|---|
| `n_games` | 487 |
| `coverage` | 0.918 |
| `corr_with_ats_residual` | +0.0144 |
| `perm_p` | 0.7568 |
| `ats_n` | 481 |
| `ats_acc` | 0.5177 |
| `ats_p` | 0.2329 |
| `top_tercile_n` | 160 |
| `top_tercile_ats_acc` | 0.4875 |
| `top_tercile_p` | 0.6536 |
| `su_acc_model` | 0.6263 |
| `su_acc_spread_only` | 0.6263 |
| `su_acc_vegas_favorite` | 0.6263 |
| `logloss_model` | 0.64346 |
| `logloss_spread_only` | 0.64005 |
| `logloss_gain` | -0.00341 |
| `flips` | 4 |
| `flip_win_rate` | 0.5000 |
| `verdict` | **`none`** |

### Comparison Across All Tested Variants

| Variant | Coverage | Corr w/ ATS Resid | `perm_p` | ATS Acc (`n=481`) | `ats_p` | Top-Tercile ATS | Log-Loss Gain | Flips (Win%) | Verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **Primary: Expanding Trailing Conf ATS** | 0.918 | +0.0144 | 0.7568 | 0.5177 | 0.2329 | 0.4875 | -0.00341 | 4 (50.0%) | `none` |
| Secondary: P4/P5 vs G5/G6 Tier | 0.998 | +0.0106 | 0.8233 | 0.4823 | 0.7941 | 0.5250 | -0.00390 | 2 (0.0%) | `none` |
| Secondary: Trailing 3-Yr Conf ATS | 0.918 | +0.0481 | 0.2979 | 0.5343 | 0.0722 | 0.4813 | -0.00325 | 2 (50.0%) | `none` |
| Secondary: Expanding Conf ATS Margin | 0.918 | +0.0344 | 0.4579 | 0.5094 | 0.3577 | 0.4875 | -0.00107 | 1 (100.0%) | `none` |

## Honest Interpretation

There is **no reliable predictive edge** in either conference tier mismatch or trailing conference bowl ATS history beyond the closing spread:

1. **Closing lines already price the P4-vs-G5 gap.** Across the 88 historical Power-vs-G5 bowl games (2014–2025), Power-conference teams went 49–39 straight up (55.7%) and **43–44–1 ATS (49.4%)**, with a mean ATS residual of +0.57 points. The tier indicator has near-zero correlation with the ATS residual ($r = +0.0106$, $p = 0.8233$) and hurts out-of-sample log loss (`-0.00390`).
2. **Conference bowl ATS records do not persist out of sample.** Although full-period 2014–2025 conference ATS records look spread out in hindsight (Big Ten 70–50 / 58.3%, FBS Independents 21–13 / 61.8%, MAC 39–29 / 57.4% vs. ACC 56–71 / 44.1% and Pac-12 28–44 / 38.9%), using strictly prior seasons to predict the next season yields $r = +0.0144$ ($p = 0.7568$), 51.77% overall ATS, **48.75%** in the highest-conviction top tercile, and worse out-of-sample log loss (`-0.00341`).
3. **Every variant returns `verdict: "none"`.** Even the 3-year window, which reaches 53.43% raw ATS ($p = 0.0722$), collapses to 48.13% in its top tercile with `perm_p = 0.2979` and negative log-loss gain (`-0.00325`), confirming noise rather than durable signal.

## 2026–27 Bracket Take (`current.json`)

Because the backtest verdict is `none`, this lens should **not** be used to override Vegas spreads. Nominally, based on 2014–2025 shrunk inter-conference bowl ATS rates (Big Ten 57.7%, Big 12 52.6%, SEC 51.0%, ACC 44.5%, Pac-12 40.2%):

| First-Round Game (Home vs Away) | Home Conf (Rate) | Away Conf (Rate) | `x` (Home - Away) | Nominal Lean |
|---|---|---|---:|---|
| BYU vs Indiana (`R1A`) | Big 12 (0.5263) | Big Ten (0.5769) | -0.0506 | Indiana |
| Tennessee vs Iowa (`R1B`) | SEC (0.5103) | Big Ten (0.5769) | -0.0666 | Iowa |
| Texas vs Boise State (`R1C`) | SEC (0.5103) | Pac-12 (0.4024) | +0.1079 | Texas |
| Miami vs Texas Tech (`R1D`) | ACC (0.4453) | Big 12 (0.5263) | -0.0810 | Texas Tech |

## Caveats

- **Conference realignment / Pac-12 discontinuity:** In ESPN's schema, the rebuilt 2026 Pac-12 (which Boise State joined from the Mountain West) shares the `Pac-12` conference label with the 2014–2023 Power-5 Pac-12 (28–44 ATS, 38.9%). Under Boise State's prior conference (Mountain West, 38–36 ATS, 51.2% shrunk), Texas vs. Boise State would be essentially even (`x ≈ -0.0016`) on trailing ATS, while still a `+1` P4-vs-G6 tier mismatch.
- **Season 2014 omitted from primary feature:** `history.json` begins in 2014, so 2014 has no prior bowl seasons in the dataset.
- **FCS Celebration Bowl omitted:** The 2023 Cricket Celebration Bowl (Florida A&M vs. Howard) is excluded from FBS conference mappings.
- **Reproducibility:** Run `python3 research/conference-power/fetch_data.py` (uses cached JSONs in `data/`) followed by `python3 research/conference-power/build_feature.py` and `python3 research/harness.py research/conference-power/feature.csv --out research/conference-power/results.json`.
