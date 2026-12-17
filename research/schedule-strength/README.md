# Schedule Strength (`schedule-strength`)

## Hypothesis

Teams whose regular-season scoring margins were built against weak schedules are overrated by raw season stats and underperform the closing Vegas spread in bowl and playoff games. Conversely, teams that faced tougher regular-season schedules should outperform the closing line.

## Data Sources

- **Historical regular-season games (2014–2025)** and **current-season games (2026)**: ESPN public college football scoreboard API (`https://site.api.espn.com/apis/site/v2/sports/football/college-football/scoreboard?seasontype=2&week=<w>&dates=<season>&groups=80&limit=200`), weeks 1–18, filtered to `completed == true`.
- Cached locally under `research/schedule-strength/data/games_<season>.json` (13 files, 10,692 completed regular-season FBS games total; 828–902 games per normal season and 542 in COVID-shortened 2020).
- **Target bowl/playoff games**: `src/data/history.json` (487 games with closing spreads, 2014–2025).
- **2026–27 CFP bracket and lines**: `src/lib/bracket.ts` and `src/data/seed.json`.
- **No lookahead**: For every bowl/playoff game with UTC kickoff timestamp `date`, ratings and schedule strength are fit strictly on completed regular-season games with `game.date < date`. For the COVID-shortened 2020 season, FBS membership for teams with 3–5 games uses only the strictly prior 2019 FBS list.

## Coverage

- **486 / 487 games (99.8%)** in `src/data/history.json`.
- The single missing game is `401551470` (2023 Cricket Celebration Bowl, Florida A&M vs. Howard), an FCS-vs-FCS matchup outside the FBS regular-season graph. Coverage across all FBS bowl and playoff games is **486 / 486 (100%)**.
- Coverage on the 12 teams in the 2026–27 CFP bracket is **12 / 12 (100%)**, with regular-season game counts matching `src/data/seed.json` exactly.

## Feature Definition

### Primary Feature (Pre-registered): SRS-based Strength of Schedule (`sos_srs`)

Before running the backtest, we pre-registered ridge-regularized **SRS Strength of Schedule differential** as the primary feature because raw opponent win percentage conflates strong Power-conference teams with high-win-total Group-of-Five opponents, while full SRS differential is dominated by raw scoring margin (already priced into `spreadClose`).

1. **FBS / FCS pooling**: Teams playing at least 6 regular-season games in season $y$ (plus teams with 3–5 games in 2020 that were FBS in 2019) receive individual team nodes; all FCS opponents (1–3 games against FBS) are pooled into a single `"FCS"` node so FCS games reflect average FCS strength (~18–22 points below average FBS) rather than shrinking toward average FBS.
2. **SRS rating fit**: On all completed regular-season games strictly before the target kickoff, fit ridge-regularized least squares on capped margins $y_k = \operatorname{clip}(\text{score}_h - \text{score}_a, -28, +28)$:
   $$\min_{R,\, \beta_{\text{HFA}}} \sum_{k} \left(R_{h_k} - R_{a_k} + \beta_{\text{HFA}}\,\mathbb{1}[\neg\text{neutral}_k] - y_k\right)^2 + \lambda \sum_i R_i^2, \quad \lambda = 0.5$$
   Ratings $R_i$ are then centered so the mean FBS team has rating $0.0$.
3. **Team SOS**: $\text{SOS}_i = \frac{1}{|G_i|} \sum_{k \in G_i} R_{\text{opp}(i,k)}$, the mean SRS rating of team $i$'s regular-season opponents (in neutral-field points relative to an average FBS team).
4. **Game feature (`feature.csv`)**:
   $$x = \text{SOS}_{\text{home}} - \text{SOS}_{\text{away}}$$
   Signed so that **positive $x$ favors the HOME team** (home faced the tougher schedule).

### Secondary Variants (Diagnostic Only)

To verify that the conclusion is not an artifact of the SRS-SOS specification, we also evaluated two standard alternatives (reported below for transparency; `feature.csv` and `results.json` use only the pre-registered primary feature):

- **Secondary A (`owp_diff`)**: $\text{OWP}_{\text{home}} - \text{OWP}_{\text{away}}$, mean opponents' win percentage excluding games against the focal team itself.
- **Secondary B (`srs_diff`)**: $\text{SRS}_{\text{home}} - \text{SRS}_{\text{away}}$, full opponent-adjusted margin differential.

## Harness Results

Exact output of `python3 research/harness.py research/schedule-strength/feature.csv --out research/schedule-strength/results.json`:

| Metric | Primary (`sos_srs`) | Secondary A (`owp_diff`) | Secondary B (`srs_diff`) |
|---|---:|---:|---:|
| Verdict | **`none`** | `none` | `none` |
| Coverage | **0.998** (486/487) | 0.998 | 0.998 |
| Corr with ATS residual | **-0.0368** | +0.0172 | +0.0162 |
| Permutation p-value | **0.4064** | 0.7001 | 0.7118 |
| LOSO ATS accuracy (`ats_n`) | **0.5281** (481) | 0.4948 (481) | 0.4906 (481) |
| ATS binomial p-value | **0.1179** | 0.6078 | 0.6758 |
| Top-tercile ATS accuracy (`n`) | **0.5375** (160) | 0.4313 (160) | 0.4375 (160) |
| Top-tercile p-value | **0.1923** | — | — |
| SU accuracy (model vs spread-only) | **0.6407** vs 0.6263 | — | — |
| Log-loss (model vs spread-only) | **0.63794** vs 0.64005 | — | — |
| Log-loss gain | **+0.00211** | -0.00276 | -0.00308 |
| SU flips (`flip_win_rate`) | **31** (**0.6129**) | 6 (0.5000) | 3 (0.3333) |

## Honest Interpretation

**Verdict: `none`.** Schedule strength does **not** provide a statistically reliable edge against the closing Vegas line in bowl and playoff games.

Two details are critical to interpret the table honestly:

1. **The correlation with the ATS residual is near zero and has the *opposite* sign of the hypothesis** (`r = -0.0368`, `perm_p = 0.4064`, full-sample OLS slope `-0.153` pts per point of SOS differential). Directly backing the tougher-schedule team (`x > 0`) went **223–257 (46.46% ATS)**.
2. **Why LOSO ATS is 52.81% despite the hypothesis failing**: `harness.py` fits the sign of the OLS slope on each training fold. Because the training slope is negative in every fold, the LOSO model actually bet **against** the tougher-schedule team (fading the schedule-strength narrative). Even in that reversed direction, the result does not clear significance (`ats_p = 0.1179`, `top_tercile_p = 0.1923`, `perm_p = 0.4064`, `logloss_gain = 0.00211 < 0.003`).
3. **Why the market already prices this**: `x` correlates with the Vegas favorite (`corr(x, -spreadClose) = +0.2878`). Closing lines already account for conference and opponent strength; if anything, the market slightly over-discounts weaker-schedule teams rather than under-discounting them, though the signal is indistinguishable from noise.
4. **Robustness**: Neither OWP (`perm_p = 0.7001`, `ats_acc = 0.4948`) nor full SRS (`perm_p = 0.7118`, `ats_acc = 0.4906`) shows any signal beyond the closing line.

## 2026–27 CFP Bracket (`current.json`)

Computed from 902 completed 2026 regular-season FBS games strictly prior to `2026-12-19T01:00:00Z` (138 FBS teams rated; estimated HFA = `+3.01` pts; pooled FCS rating = `-21.30` pts):

| Seed | Team | Conf | Record | SOS (pts) | FBS SOS Rank | SRS (pts) | Raw Margin | OWP |
|---:|---|---|---|---:|---:|---:|---:|---:|
| 5 | Texas | SEC | 10-3 | +8.87 | #1 | +16.83 | +12.23 | 0.658 |
| 1 | Georgia | SEC | 12-1 | +3.29 | #24 | +23.46 | +29.15 | 0.543 |
| 6 | Tennessee | SEC | 10-2 | +2.92 | #27 | +16.32 | +16.58 | 0.506 |
| 8 | BYU | Big 12 | 10-2 | +2.71 | #29 | +12.04 | +13.00 | 0.549 |
| 7 | Miami | ACC | 11-2 | +2.19 | #36 | +16.55 | +21.69 | 0.619 |
| 2 | Utah | Big 12 | 13-0 | +2.04 | #39 | +16.70 | +18.39 | 0.550 |
| 3 | Notre Dame | Independent | 11-1 | +1.78 | #42 | +20.58 | +26.08 | 0.538 |
| 10 | Texas Tech | Big 12 | 11-2 | +1.61 | #43 | +13.62 | +13.54 | 0.542 |
| 9 | Indiana | Big Ten | 11-2 | +1.48 | #49 | +13.79 | +17.54 | 0.532 |
| 11 | Iowa | Big Ten | 10-2 | +0.74 | #54 | +13.10 | +16.83 | 0.489 |
| 4 | Wake Forest | ACC | 12-1 | -0.24 | #63 | +16.51 | +25.92 | 0.514 |
| 12 | Boise State | Pac-12 | 11-2 | -3.19 | #83 | +8.47 | +12.23 | 0.476 |

### First-Round Picks (by tougher SOS, `x = SOS_home - SOS_away`)

| Slot | Matchup (Home vs Away) | Home SOS | Away SOS | `x` | Lens Favors | Vegas Line |
|---|---|---:|---:|---:|---|---|
| R1A | BYU vs Indiana | +2.71 | +1.48 | +1.227 | **BYU** | IU -1.5 |
| R1B | Tennessee vs Iowa | +2.92 | +0.74 | +2.180 | **Tennessee** | TENN -4.5 |
| R1C | Texas vs Boise State | +8.87 | -3.19 | +12.062 | **Texas** | TEX -18.5 |
| R1D | Miami vs Texas Tech | +2.19 | +1.61 | +0.583 | **Miami** | MIA -8.5 |

Because the historical backtest verdict is `none` (and the empirical ATS slope was slightly negative rather than positive), these picks reflect schedule-strength ordering only and should not be treated as a validated ATS edge.

## Caveats

- **Postseason rounds within the same year**: Only regular-season (`seasontype=2`) games are included in the SRS/SOS graph, matching `scripts/build-history.ts` and `src/data/seed.json`. Earlier CFP rounds in the same postseason (for QF/SF/F games) are not added to opponent schedules.
- **FCS pooling**: All FCS opponents are pooled into a single node, so playing a top-5 FCS team (e.g., North Dakota State) is treated the same as playing a bottom-tier FCS team.
- **Margin cap and ridge penalty**: Margins are capped at $\pm 28$ points with $\lambda = 0.5$; while standard in CFB SRS models, these are fixed modeling choices.
- **Opt-outs and coaching changes**: Bowl-season roster opt-outs and transfer-portal departures introduce large idiosyncratic noise in bowl ATS residuals that regular-season schedule strength cannot capture.
- **2020 COVID season**: Reduced non-conference play in 2020 (542 games total) creates weaker cross-conference connectivity in the SRS graph for that single season.
