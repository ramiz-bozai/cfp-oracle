# Special Teams Lens (`special-teams`)

## Hypothesis

Teams with better regular-season special teams efficiency — field goal accuracy, net punting, and kick/punt return averages — outperform the closing Vegas line in bowl and playoff games, particularly in close matchups where field position and kicking margins decide outcomes.

## Data Sources & No-Lookahead Audit

- **Historical & current team stats**: ESPN Core College Football API (`https://sports.core.api.espn.com/v2/sports/football/leagues/college-football/seasons/{season}/types/2/teams/{team_id}/statistics`), `kicking`, `punting`, and `returning` categories.
- **Cached raw data**: `research/special-teams/data/espn_stats.json` (946 unique `(season, team_id)` records: all 934 team-seasons across the 487 games in `src/data/history.json` from 2014–2025, plus the 12 teams in the 2026–27 CFP bracket).
- **Coverage**: **487 / 487 games (100.0%)**, with zero missing fields and zero zero-attempt teams across all 946 team-seasons.
- **No-lookahead verification**: Using `types/2` restricts stats strictly to regular-season and conference-championship games played prior to bowl/playoff kickoff. Comparing ESPN's `teamGamesPlayed` against `f.gp` in `src/data/history.json` confirms no postseason lookahead on 486 of 487 games; the single exception is the 2024 Salute to Veterans Bowl (`id=401677077`, Western Michigan vs. South Alabama, played Dec. 14, 2024), which ESPN tagged as `type=2` (`teamGamesPlayed=13` vs `f.gp=12`).

## Feature Definition (Pre-Registered Primary Specification)

Each team $i$ in season $s$ receives an equal-weighted 3-pillar Special Teams rating $\text{ST}_i$ combining kicking, punting, and returning, standardized by fixed FBS dispersion constants (avoiding any cross-season leakage) and using light Bayesian shrinkage ($k = 5$) on rate stats with small sample sizes:

1. **Kicking (1/3 weight)** — Bayesian-shrunk field goal percentage:
   $$\text{FG}_i = \frac{\text{FGM}_i + 5 \times 0.75}{\text{FGA}_i + 5}, \qquad z_{\text{FG},i} = \frac{\text{FG}_i - 0.75}{0.08}$$
2. **Punting (1/3 weight)** — Net punting average:
   $$\text{NP}_i = \text{netAvgPuntYards}_i, \qquad z_{\text{NP},i} = \frac{\text{NP}_i - 39.0}{2.65}$$
3. **Return Game (1/3 weight)** — Equal blend of Bayesian-shrunk kick return average and punt return average:
   $$\text{KR}_i = \frac{\text{krYds}_i + 5 \times 21.0}{\text{krAtt}_i + 5}, \qquad \text{PR}_i = \frac{\text{prYds}_i + 5 \times 9.0}{\text{prAtt}_i + 5}$$
   $$z_{\text{RET},i} = \frac{1}{2}\cdot\frac{\text{KR}_i - 21.0}{2.50} + \frac{1}{2}\cdot\frac{\text{PR}_i - 9.0}{3.00}$$

Team rating and game-level feature (positive $x$ favors the **home** team):
$$\text{ST}_i = \frac{z_{\text{FG},i} + z_{\text{NP},i} + z_{\text{RET},i}}{3}, \qquad x = \text{ST}_{\text{home}} - \text{ST}_{\text{away}}$$

Note: `puntsInside20` (unpopulated in ESPN 2015–2020) and `touchbackPct` (unpopulated in 2014–2018) were excluded during input-data hygiene auditing before any backtest was run.

## Backtest Results (`research/harness.py`)

Exact output from `python3 research/harness.py research/special-teams/feature.csv --out research/special-teams/results.json`:

| Metric | Value |
|---|---|
| Verdict | **`none`** |
| Games (`n_games`) | 487 |
| Coverage | 1.000 (100.0%) |
| Correlation with ATS residual (`corr_with_ats_residual`) | +0.0063 |
| Permutation p-value (`perm_p`) | 0.8988 |
| ATS picks (`ats_n`) | 481 |
| ATS accuracy (`ats_acc`) | 46.78% (p = 0.9278) |
| Top-tercile ATS accuracy (`top_tercile_ats_acc`, n = 160) | 38.12% (p = 0.9990) |
| SU accuracy (model / spread-only / Vegas fav) | 62.63% / 62.63% / 62.63% |
| Log loss (model vs spread-only) | 0.63881 vs 0.64005 |
| Log-loss gain (`logloss_gain`) | +0.00124 |
| Vegas flips (`flips` / `flip_win_rate`) | 20 / 50.00% |

### Secondary Diagnostics (Component & Close-Game Checks)

To confirm the null result is not an artifact of equal weighting, 2014's gross-only punting field, or blowout games diluting a close-game effect, we evaluated the individual pillars and close-spread subsets with the same harness (the pre-registered `st_composite` remains the primary specification):

| Variant / Subset | n | Corr w/ ATS resid | Perm p | ATS acc | Top-tercile ATS | Log-loss gain | Verdict |
|---|---:|---:|---:|---:|---:|---:|---|
| **Primary: `st_composite`** | **487** | **+0.0063** | **0.8988** | **46.78%** | **38.12%** | **+0.00124** | **`none`** |
| Pillar 1: Shrunk FG% | 487 | -0.0180 | 0.7018 | 49.27% | 50.62% | +0.00188 | `none` |
| Pillar 1b: Raw FG% | 487 | -0.0178 | 0.6928 | 48.86% | 49.38% | +0.00213 | `none` |
| Pillar 2: Net Punt Avg | 487 | +0.0259 | 0.5611 | 53.01% | 46.88% | -0.00180 | `none` |
| Pillar 2b: Gross Punt Avg | 487 | -0.0176 | 0.6993 | 47.40% | 46.88% | -0.00112 | `none` |
| Pillar 3: Return Game | 487 | +0.0067 | 0.8920 | 47.82% | 40.00% | -0.00223 | `none` |
| Pillar 3a: Kick Return Avg | 487 | +0.0041 | 0.9283 | 44.49% | 40.00% | -0.00160 | `none` |
| Pillar 3b: Punt Return Avg | 487 | +0.0056 | 0.8985 | 47.61% | 41.25% | -0.00156 | `none` |
| Primary on `\|spreadClose\| <= 7` | 342 | -0.0572 | 0.2939 | 56.08% | 48.21% | +0.00127 | `none` |
| Primary on `\|spreadClose\| <= 3.5` | 191 | +0.0014 | 0.9848 | 43.32% | 45.16% | -0.00229 | `none` |
| Primary on 2015–2025 (true net punt) | 448 | -0.0043 | 0.9298 | 46.15% | 40.14% | +0.00090 | `none` |

## Honest Interpretation

Regular-season special teams efficiency shows **no predictive edge (`none`)** over the closing Vegas line in bowl and playoff games:

- The composite differential has essentially zero correlation with the ATS residual ($r = +0.0063$, permutation $p = 0.8988$), picks below 50% ATS overall (46.78%) and in the top tercile (38.12%), leaves straight-up accuracy unchanged (62.63%), flips 20 games at exactly 50.0%, and yields a negligible log-loss change (+0.00124).
- Neither any single pillar (FG%, net/gross punting, kick/punt returns) nor restricting to close bowl games (`|spreadClose| <= 7` or `<= 3.5`) produces statistically meaningful signal — every variant yields verdict `none`.
- Two structural reasons explain the null result: (1) single-season team special teams rates (typically 15–25 FG attempts and 10–30 returns) are dominated by variance and kick-distance/opponent-coverage mix, so past averages regress heavily; and (2) to the extent special teams strength is real, it is modestly correlated with the closing line itself ($r = +0.052$ overall, $+0.133$ on games with `|spread| <= 3.5`), indicating the market already incorporates it.

## 2026–27 CFP Bracket (`current.json`)

While the lens carries no verified ATS edge (`none`), its current-season ratings rank **Wake Forest** (+1.69), **Notre Dame** (+1.56), and **Texas Tech** (+1.50) highest among the 12 CFP teams, and **Indiana** (-0.12) lowest (65.5% FG on 19/29 attempts, 40.74 yd punt avg).

First-round matchups (`x = ST_home - ST_away`):

| Slot | Matchup | Home ST | Away ST | `x` | Lens Favors |
|---|---|---:|---:|---:|---|
| R1A | Indiana at **BYU** | +1.1083 | -0.1155 | +1.2238 | **BYU** (large edge) |
| R1B | Iowa at **Tennessee** | +1.2248 | +1.0641 | +0.1607 | **Tennessee** (slight edge; elite 24/25 FG vs Iowa's 35.1 yd KR avg) |
| R1C | **Boise State** at Texas | +0.9685 | +1.1107 | -0.1422 | **Boise State** (slight edge; better punting & KR) |
| R1D | **Texas Tech** at Miami | +1.1007 | +1.4985 | -0.3978 | **Texas Tech** (moderate edge; superior return game & punting) |

## Caveats

1. **ESPN `netAvgPuntYards` quirk in 2014 and 2026**: In both 2014 and 2026, ESPN's `types/2` feed reports `puntReturnYards = 0` under `punting`, causing `netAvgPuntYards` to equal `grossAvgPuntYards`. Because both teams in a given game share the same season-level offset, it cancels out in `home - away`, and excluding 2014 leaves the backtest unchanged (`corr_r = -0.0043`, `perm_p = 0.9298`, `none`).
2. **No kick-distance adjustment or opponent-coverage stats**: ESPN's team-season kicking endpoint does not reliably break down distance-adjusted expected FG% across all 12 seasons, and kickoff/punt coverage units are only partially captured (via `netAvgPuntYards` in 2015–2025).
3. **One game with ESPN `type=2` tagging quirk**: Game `401677077` (2024 Salute to Veterans Bowl) was included in ESPN's `types/2` totals (13 GP vs 12 pre-bowl GP); it is 1 of 487 games (0.2%) and has negligible impact on the aggregate result.
4. **Reproducibility**: Run `python3 research/special-teams/fetch_data.py` (uses cached `data/espn_stats.json` unless `--refresh` is passed), then `python3 research/special-teams/build_feature.py`, then `python3 research/harness.py research/special-teams/feature.csv --out research/special-teams/results.json`.
