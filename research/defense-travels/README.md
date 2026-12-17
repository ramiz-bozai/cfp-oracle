# Defense Travels (`defense-travels`)

## Hypothesis

Teams built on defense (low points/yards allowed, defensive disruption via takeaways and sacks) outperform offense-first teams in bowl and playoff games relative to the Vegas closing line.

Crucially, raw defensive quality (`-papg`) is already confounded with overall team strength and priced into `spreadClose`. The true "defense travels" test is **defense-vs-offense identity**: holding overall quality constant, does a team whose strength comes from defense rather than offense cover the closing spread at a higher rate in postseason play?

## Data Sources & Leakage Control

1. **`src/data/history.json`** (487 bowl and playoff games, 2014–2025): Built by `scripts/build-history.ts` from ESPN regular-season (`seasontype=2` / `types/2`) schedules and statistics strictly prior to each bowl game. Provides 100% coverage (487/487 games) for `papg`, `ppg`, `takeawaysPerG`, `sacksPerG`, and `ypp` (except 2023 FAMU vs Howard where `ypp = 0`).
2. **ESPN Site API team opponent stats & bowl boxscores** (`research/defense-travels/data/espn_team_stats.json` and `espn_bowl_boxscores.json`, collected by `research/defense-travels/collect.py`):
   - Fetched opponent yards and plays from `site.api.espn.com/.../teams/{id}/statistics?season={y}` for all 934 historical team-seasons plus the 12 teams in 2026.
   - **Lookahead check:** For completed seasons, ESPN's `site.api.espn.com` endpoint returns full-season totals (including postseason games) even when `seasontype=2` is passed. To prevent lookahead, `collect.py` also caches all 487 bowl boxscores (`summary?event={id}`), and `build.py` subtracts postseason opponent yards and plays whenever `opp_gp > regular_season_gp`.
   - **Coverage gap:** ESPN omits opponent passing/rushing yards for 6 of the 12 historical seasons (2015–2019 and 2022, returning only opponent `scoring`), leaving only 242/487 games (49.7%) with opponent yards per play. Because `< 60%` coverage is classified as `insufficient-data`, opponent YPP is evaluated as a secondary diagnostic rather than in the primary feature.
3. **`src/data/seed.json` & `src/lib/bracket.ts`**: Current 2026–27 regular-season stats and DraftKings first-round lines for the 12 CFP teams.

No lookahead is present in any metric used in `feature.csv` or `current.json`.

## Coverage

- **Primary feature (`feature.csv`)**: **487 / 487 games (100.0%)** across all 12 seasons (2014–2025).
- **Current 2026–27 bracket (`current.json`)**: **12 / 12 teams (100.0%)** and all 4 first-round games.

## Pre-Registered Feature Definition

For each team \(i\) in season \(s\), let \(z_s(\cdot)\) denote the within-season z-score computed across all unique bowl teams in season \(s\) (all regular-season, pre-bowl values; within-season standardization removes era scoring drift and the 2014–2018 vs. 2019–2025 ESPN `fumblesRecovered` reporting change in `takeawaysPerG`):

- **Defensive Score:**
  `D_i = 0.50 * z_s(-papg_i) + 0.25 * z_s(takeawaysPerG_i) + 0.25 * z_s(sacksPerG_i)`
- **Offensive Score:**
  `O_i = z_s(ppg_i)`
- **Team Defense-vs-Offense Identity:**
  `Identity_i = D_i - O_i`
  (positive = defense-first team; negative = offense-first team; near 0 = balanced)
- **Game Feature (`x`, positive favors HOME):**
  `x = Identity_home - Identity_away`

For the 12 elite teams in `current.json` (2026–27), per-team z-scores are standardized against the modern-era (2019–2025, `n = 542`) historical bowl-pool means and standard deviations so values sit on the same scale as the backtest rather than being compressed to a 12-team elite sample.

## Standard Harness Results (`results.json`)

Command: `python3 research/harness.py research/defense-travels/feature.csv --out research/defense-travels/results.json`

| Metric | Primary (`feature.csv`) |
|---|---|
| `n_games` | 487 |
| `coverage` | 1.000 |
| `corr_with_ats_residual` | +0.0548 |
| `perm_p` | 0.2354 |
| `ats_n` | 481 |
| `ats_acc` | 0.5073 (50.73%) |
| `ats_p` | 0.3922 |
| `top_tercile_n` | 160 |
| `top_tercile_ats_acc` | 0.5625 (56.25%) |
| `top_tercile_p` | 0.0664 |
| `su_acc_model` | 0.6386 (vs. 0.6263 spread-only) |
| `logloss_model` | 0.63913 (vs. 0.64005 spread-only) |
| `logloss_gain` | +0.00092 |
| `flips` | 22 |
| `flip_win_rate` | 0.6364 (14/22) |
| **`verdict`** | **`none`** |

### Secondary Diagnostic Variants (for transparency only; primary specification retained)

| Variant | Coverage | Corr w/ ATS | `perm_p` | ATS Acc | Top-Tercile ATS (p) | SU Acc | Flips (Win%) | Logloss Gain | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| **Primary (pre-registered)** | 1.000 | +0.0548 | 0.2354 | 50.73% | 56.25% (0.0664) | 63.86% | 22 (63.6%) | +0.00092 | `none` |
| Pure scoring identity `z(-papg) - z(ppg)` | 1.000 | +0.0835 | 0.0632 | 51.77% | 57.50% (0.0343) | 64.89% | 35 (65.7%) | +0.00228 | `weak` |
| Raw defensive strength `D_home - D_away` | 1.000 | +0.0453 | 0.3332 | 50.31% | 48.75% (0.6536) | 63.86% | 22 (63.6%) | +0.00125 | `none` |
| Yards-allowed efficiency identity (opp YPP subset) | 0.497 | -0.0219 | 0.7406 | 47.19% | 46.25% (0.8480) | 63.45% | 4 (100.0%) | -0.00261 | `insufficient-data` |

## Honest Interpretation

- **Verdict is `none`.** Across all 487 bowl and playoff games from 2014–2025, our pre-registered Defense Travels index moves in the hypothesized positive direction (`r = +0.0548`), improves straight-up accuracy slightly (`63.86%` vs `62.63%`, hitting `14/22 = 63.6%` on Vegas flips), and shows a modest tail effect in the top tercile of identity mismatches (`56.25%` ATS, `p = 0.0664`). However, overall ATS accuracy is `50.73%` (`p = 0.3922`) — well below the `52.38%` break-even threshold — and permutation `p = 0.2354` is indistinguishable from noise.
- **Why the pure scoring variant (`weak`) outperformed the havoc-weighted primary:** Stripping out `takeawaysPerG` and `sacksPerG` and using pure scoring identity (`z(-papg) - z(ppg)`) raises the correlation to `+0.0835` (`perm_p = 0.0632`), top-tercile ATS to `57.50%` (`p = 0.0343`), and straight-up accuracy to `64.89%` (`23/35 = 65.7%` on flips). This aligns with standard football analytics: regular-season takeaways are high-variance and mean-reverting, so weighting them diluted the cleaner structural signal of low-scoring defensive identity. Even so, the pure scoring variant still falls short of the 52.38% ATS break-even (`51.77%`), so the closing market prices most of "defense travels" accurately.
- **Raw defense vs. identity:** Raw defensive strength (`D_home - D_away`) had near-zero ATS signal (`50.31%`, top tercile `48.75%`), confirming that raw defense is already baked into the closing spread.

## 2026–27 CFP First-Round Take (`current.json`)

| Slot | Matchup | Home ID | Away ID | `x` (Home - Away) | Lens Favors | Current Spread |
|---|---|---:|---:|---:|---|---|
| R1A | Indiana at BYU | +0.024 | +0.999 | **-0.975** | **Indiana** | BYU +1.5 (IU -1.5) |
| R1B | Iowa at Tennessee | +2.005 | +1.630 | **+0.375** | **Tennessee** | TENN -4.5 |
| R1C | Boise State at Texas | +1.035 | -1.850 | **+2.885** | **Texas** | TEX -18.5 |
| R1D | Texas Tech at Miami | -1.826 | -0.587 | **-1.239** | **Texas Tech** | MIA -8.5 |

- **Biggest mismatch:** **Texas** over **Boise State** (`x = +2.885`, classic defense-leaning SEC squad vs. offense-first Broncos).
- **Only contrarian lean vs. Vegas:** **Texas Tech** (+8.5) over **Miami** (`x = -1.239`); both are offense-first, but Miami is extreme offense-first (41.9 ppg, 1.08 takeaways/g) while Texas Tech brings high defensive havoc (3.46 sacks/g, 1.85 takeaways/g).
- **Defense-on-defense battle:** **Tennessee** (`+2.005`) vs. **Iowa** (`+1.630`) pits the two most defense-built teams in the entire 12-team field against each other; Tennessee's nation-leading pass rush (4.25 sacks/g) and takeaways (2.00/g) narrowly edge Iowa's lower points allowed (11.75 vs. 14.00 papg).

## Caveats

- **Opponent-strength adjustment:** `papg` and `ppg` in `history.json` are unadjusted for regular-season strength of schedule (e.g., an elite G5 offense or defense vs. an SEC/Big Ten schedule). Opponent-adjusted defensive/offensive efficiency (such as pre-bowl SP+ or FPI splits) could sharpen the identity separation, though historical pre-bowl snapshots are not freely available via public APIs without paywalls or lookahead.
- **ESPN `fumblesRecovered` regime change (2014–2018 vs. 2019–2025):** `history.json` has `fumblesRecovered = 0` for all teams in 2014–2018, so `takeawaysPerG` reflects interceptions only in those 5 seasons. Within-season z-scoring removes the mean/variance shift across eras, and the pure-scoring diagnostic avoids `takeawaysPerG` altogether.
- **Bowl opt-outs and portal era:** Modern bowl games (especially non-CFP bowls from 2021–2025) suffer from defensive and offensive opt-outs that regular-season stats cannot see.
- **Pre-registration discipline:** The pure scoring identity variant (`verdict: "weak"`) was evaluated as a secondary diagnostic and not promoted post-hoc to replace the pre-registered primary feature (`verdict: "none"`).
