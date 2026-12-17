# QB Experience (`qb-experience`)

## Hypothesis

Teams starting an experienced quarterback (more career starts) outperform those starting a young or backup quarterback in bowl and playoff games, relative to the closing Vegas spread.

## Data Sources

All data is collected from public, unauthenticated ESPN APIs and cached under `research/qb-experience/data/`:

- **Game summaries / boxscores / play-by-play**: `https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event=<id>` (`collect.py` -> `data/games_qbs.json`).
- **Athlete career seasons & game logs**: `https://site.web.api.espn.com/apis/common/v3/sports/football/college-football/athletes/<id>/stats` and `.../gamelog?season=<year>` (`collect.py` -> `data/athletes_gamelogs.json`). ESPN athlete IDs persist across FBS transfers, capturing multi-school career starts.
- **2026–27 CFP bracket**: `src/lib/bracket.ts` team IDs and matchups, paired with each team's 2026 regular-season schedule (`.../teams/<id>/schedule?season=2026&seasontype=2`) to identify the starter entering the playoff (`build_current.py` -> `data/current_qbs.json`, `current.json`).

## Coverage

- **479 / 487 games (98.4%)** in `src/data/history.json` have non-missing `x`.
- **8 missing games**:
  - 6 games have no ESPN boxscore/passers because they were cancelled / no-contest bowl games (2018 First Responder Bowl, two 2020 COVID cancellations, three 2021 COVID cancellations).
  - 2 games (2014 Russell Athletic Bowl and 2016 Texas Bowl) started Trevor Knight (`534449`), whose ESPN gamelog endpoint returns zero games.

## Feature Definition (Pre-Registered Primary)

For each team in a bowl game:
1. **Starting QB**: the team's passer who recorded the first pass attempt or sack in chronological ESPN play-by-play (`drives.previous`), excluding single-attempt trick passers when another passer has `>= 5` attempts, and falling back to the boxscore passing-attempts leader if play-by-play is unavailable. Using the kickoff starter rather than the boxscore attempts leader avoids lookahead from in-game injuries or benchings.
2. **Pre-game career starts (`career_starts`)**: count of games in the QB's ESPN college gamelog strictly prior to kickoff (`gameDate < bowl_date` and `eventId != bowl_id`) in which the QB recorded `passingAttempts >= 10` or `(passingAttempts + rushingAttempts) >= 15`. The combined pass+rush threshold accommodates run-heavy/option QBs while filtering out garbage-time cameos.
3. **Feature (`x`)**:
   $$x = \ln(1 + \text{home\_career\_starts}) - \ln(1 + \text{away\_career\_starts})$$
   Signed so that **positive `x` favors the HOME team**. The `log1p` transform reflects diminishing returns to experience (the gap between a 0-start backup/freshman and a 12-start starter is much larger than between 24 and 36 starts).

No post-kickoff statistics or future seasons are used. (ESPN's `experience.years` field on the athlete core endpoint was intentionally avoided because it reflects an athlete's *final* college class rather than their class in the historical season.)

Across the 958 team-games with data, starting QBs averaged **19.96** prior starts (median 18, range 0–63), with **107 (11.2%)** making at most their 4th career start (`<= 3` prior starts).

## Harness Backtest Results (`results.json`)

Command: `python3 research/harness.py research/qb-experience/feature.csv --out research/qb-experience/results.json`

| Metric | Value |
|---|---|
| `n_games` | 487 |
| `coverage` | 0.984 |
| `corr_with_ats_residual` | +0.0905 |
| `perm_p` | 0.0472 |
| `ats_n` | 481 |
| `ats_acc` | 0.5489 |
| `ats_p` | 0.0179 |
| `top_tercile_n` | 160 |
| `top_tercile_ats_acc` | 0.5188 |
| `top_tercile_p` | 0.3464 |
| `su_acc_model` | 0.6140 |
| `su_acc_spread_only` | 0.6263 |
| `su_acc_vegas_favorite` | 0.6263 |
| `logloss_model` | 0.64138 |
| `logloss_spread_only` | 0.64005 |
| `logloss_gain` | -0.00133 |
| `flips` | 14 |
| `flip_win_rate` | 0.2857 |
| **`verdict`** | **`edge`** |

### Pre-Planned Specification Variants (Reported for Transparency)

`feature.csv` and `results.json` use the pre-registered primary specification (`primary_log1p_starts`). All other reasonable definitions tested during verification are reported below:

| Variant | Verdict | Corr (`r`) | `perm_p` | ATS Acc (`n`) | `ats_p` | Top-Tercile ATS | Logloss Gain | Flips (Win%) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **`primary_log1p_starts` (primary)** | **`edge`** | **+0.0905** | **0.0472** | **0.5489 (481)** | **0.0179** | **0.5188** | **-0.00133** | **14 (28.6%)** |
| `raw_starts_diff` | `none` | +0.0569 | 0.2177 | 0.5426 (481) | 0.0340 | 0.5188 | -0.00113 | 12 (33.3%) |
| `log1p_career_att` | `none` | +0.0612 | 0.1775 | 0.5301 (481) | 0.1008 | 0.5062 | -0.00364 | 5 (20.0%) |
| `log1p_career_gp` | `edge` | +0.1008 | 0.0262 | 0.5468 (481) | 0.0224 | 0.5125 | +0.00346 | 29 (62.1%) |
| `career_seasons_diff` | `none` | +0.0196 | 0.6588 | 0.5146 (480) | 0.2765 | 0.4750 | +0.00032 | 11 (45.5%) |

### Era & Playoff Breakdown (Diagnostic)

| Subset | N | Corr(`x`, `r`) | Naive ATS (`x > 0` -> Home) |
|---|---:|---:|---:|
| 2014–2019 (pre-portal/opt-out era) | 238 | -0.0161 | 110 / 226 (48.7%) |
| 2020–2025 (portal/opt-out era) | 241 | +0.1757 | 137 / 231 (59.3%) |
| Non-CFP bowls | 457 | +0.0854 | 232 / 435 (53.3%) |
| CFP playoff games | 22 | +0.2945 | 15 / 22 (68.2%) |

In 2020–2025, `corr(x, r)` was positive in all six individual seasons (`+0.253`, `+0.049`, `+0.227`, `+0.123`, `+0.336`, `+0.211`).

## Honest Interpretation

The pre-registered QB Experience feature clears the harness's **`edge`** threshold (`ats_acc = 54.89% > 52.38%`, `ats_p = 0.0179`, `perm_p = 0.0472`). However, the signal comes with important nuances:

1. **Regime-dependent ATS signal**: Almost the entire edge appears in the 2020–2025 transfer-portal and bowl opt-out era (+0.1757 correlation, 59.3% naive ATS), while 2014–2019 was essentially flat (-0.0161, 48.7%). That aligns with the real-world mechanism: modern bowls feature far more late-announced opt-outs and portal departures forcing teams into inexperienced backups.
2. **Non-monotonic top tercile**: Top-tercile ATS accuracy (`51.88%`, `p = 0.3464`) is *lower* than overall ATS accuracy (`54.89%`), suggesting the market does price the most extreme, well-publicized backup situations while still under-adjusting on moderate experience gaps.
3. **Weak straight-up / probability calibration**: Adding `primary_log1p_starts` to the spread-only logistic model slightly *worsened* log loss (`-0.00133`) and straight-up accuracy (`61.40%` vs `62.63%`), winning only 4 of 14 Vegas-favorite flips (`28.6%`). (By contrast, `log1p_career_gp` did improve log loss by `+0.00346` with 62.1% flip win rate, though we keep our pre-registered primary feature as the official result.)

Overall, QB experience is a **legitimate but modest ATS signal** in modern postseason football — useful as one lens among several, not a standalone straight-up upset engine.

## Caveats

- **CFP vs. non-CFP bowl dynamics**: Most of the 2020–2025 signal occurs in non-CFP bowls where opt-outs and transfers are common. CFP starting QBs rarely opt out, and the historical CFP sample is small (`n = 22`).
- **Kickoff starter identification**: Identifying the bowl starter from ESPN play-by-play avoids in-game injury lookahead, but assumes the starting QB was known before kickoff (true for almost all bowls, though occasional game-time decisions exist). Two non-QB trick passers on opening drives (Demarcus Ayers in 2015, Tutu Atwell in 2019) matched the 2-attempt PBP filter out of 962 team-games (0.2%).
- **FCS / JUCO history**: ESPN college-football gamelogs track FBS appearances under an athlete's ID; prior FCS or JUCO starts not linked to that ESPN ID are not counted.
- **Borderline significance**: `perm_p = 0.0472` is close to the 0.05 cutoff, and alternative linear/attempt specifications (`raw_starts_diff`, `log1p_career_att`, `career_seasons_diff`) returned `verdict = none`.

## 2026–27 CFP Bracket (`current.json`)

Starting QBs were identified from each team's most recent completed 2026 regular-season game (Nov 28 – Dec 6, 2026), with `career_starts` counted strictly before `2026-12-18`.

### Team Values

| Seed | Team | Starting QB | Prior Starts | `log1p(starts)` | Career GP | Career Att | Seasons |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | Georgia | Gunner Stockton | 31 | 3.4657 | 35 | 763 | 4 |
| 2 | Utah | Devon Dampier | 39 | 3.6889 | 46 | 1,155 | 4 |
| 3 | Notre Dame | CJ Carr | 23 | 3.1781 | 24 | 635 | 2 |
| 4 | Wake Forest | Gio Lopez | 37 | 3.6376 | 39 | 950 | 4 |
| 5 | Texas | Arch Manning | 29 | 3.4012 | 37 | 883 | 4 |
| 6 | Tennessee | George MacIntyre | 8 | 2.1972 | 12 | 193 | 2 |
| 7 | Miami | Darian Mensah | 40 | 3.7136 | 40 | 1,213 | 3 |
| 8 | BYU | Bear Bachmeier | 26 | 3.2958 | 26 | 714 | 2 |
| 9 | Indiana | Josh Hoover | 44 | 3.8067 | 46 | 1,437 | 5 |
| 10 | Texas Tech | Thomas Castellanos | 39 | 3.6889 | 48 | 969 | 5 |
| 11 | Iowa | Hank Brown | 14 | 2.7081 | 18 | 336 | 4 |
| 12 | Boise State | Maddux Madsen | 42 | 3.7612 | 47 | 1,179 | 5 |

*(Note: Texas Tech's season passing-yards leader was Will Hammond, but Thomas Castellanos started their final 5 consecutive games including the Dec 5 Big 12 Championship.)*

### First-Round Matchups (Positive `x` Favors Home)

| Slot | Home (QB, Starts) | Away (QB, Starts) | `x` | Lens Favors |
|---|---|---|---:|---|
| R1A | BYU (Bear Bachmeier, 26) | Indiana (Josh Hoover, 44) | -0.5108 | **Indiana** |
| R1B | Tennessee (George MacIntyre, 8) | Iowa (Hank Brown, 14) | -0.5108 | **Iowa** |
| R1C | Texas (Arch Manning, 29) | Boise State (Maddux Madsen, 42) | -0.3600 | **Boise State** |
| R1D | Miami (Darian Mensah, 40) | Texas Tech (Thomas Castellanos, 39) | +0.0247 | **Miami** (virtually even) |
