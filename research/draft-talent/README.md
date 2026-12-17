# NFL Draft Talent (`draft-talent`)

## Hypothesis

Teams with more NFL draft talent outperform the closing point spread in bowl and playoff games, unless their draft-eligible stars opt out of the bowl.

## Data Sources

All raw data is public and cached in `research/draft-talent/data/` via `collect_data.py`:

1. **Historical NFL Draft Picks (2011–2026 drafts):** `nflverse/nflverse-data` [`draft_picks.csv`](https://github.com/nflverse/nflverse-data/releases/download/draft_picks/draft_picks.csv) (sourced from Pro-Football-Reference), cached at `data/nflverse_draft_picks.csv`. Covers every pick in the 2015–2026 NFL Drafts (following the 2014–2025 CFB seasons) plus 2011–2014 for trailing-pipeline diagnostics.
2. **Bowl Participation / Opt-Out Proxy (487 games):** ESPN CFB Game Summary API (`https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event=<id>`), cached at `data/bowl_participants.json`. Records per-team boxscore participants and whether the `defensive` tackle category was populated for that game.
3. **2026–27 CFP Current Bracket Projections:** Tankathon [2027 NFL Draft Big Board](https://www.tankathon.com/nfl/big_board) (top 168 ranked prospects as of December 2026), cached at `data/tankathon_2027_big_board.json`.

## Coverage

- **487 / 487 games (100.0%)** in `src/data/history.json` (2014–2025 seasons), with all 137 unique schools mapped cleanly to PFR college names.
- **481 / 487 games** have non-empty ESPN boxscores (the 6 games with empty boxscores are canceled/no-contest bowls from 2018, 2020, and 2021; those fall back to unadjusted draft value).

## Exact Feature Definition

### Primary Specification (Pre-Registered)

For each team in a season-$s$ bowl or playoff game, take all players drafted from that school in the immediately following NFL Draft ($s+1$). Assign each drafted player at overall pick $p \in [1, 264]$ a smooth, parameter-free logarithmic draft value:

$$V(p) = \ln\!\left(\frac{265}{p}\right)$$

(Pick #1 = 5.58, #10 = 3.28, #32 = 2.11, #64 = 1.42, #100 = 0.97, #168 = 0.46, #257 = 0.03.)

To account for bowl opt-outs and absences systematically across all 12 seasons:
- Offensive skill/specialist players (`QB, RB, WR, TE, K, P`) are checked against the game's ESPN boxscore (`bowl_participants.json`); those absent from a non-empty boxscore receive `0` value.
- Defensive players (`DL, LB, DB`) are checked against the boxscore **only when ESPN populated the `defensive` stat category** for that game (2023–2025); in 2014–2022 ESPN's historical summary API omits defensive tackle tables, so defensive players are retained at full value there to avoid false opt-out flags.
- Offensive linemen (`OL/T/G/C`) and long snappers (`LS`) do not generate boxscore stats and are retained at full value.

The game feature is signed so positive favors the **home** team:

$$x = \text{ActiveDraftVal}_{\text{home}} - \text{ActiveDraftVal}_{\text{away}}$$

### Opt-Out Diagnostics

Over observable drafted players in games with boxscores, the missing-from-boxscore rate tracks the real-world rise of bowl opt-outs and confirms that CFP players rarely opt out:

| Subset | Missing Observable Drafted Players | Total Observable | Rate |
|---|---:|---:|---:|
| 2014–2017 bowls | 39 | 301 | 13.0% |
| 2018–2021 bowls | 83 | 324 | 25.6% |
| 2022–2025 bowls | 233 | 725 | 32.1% |
| CFP playoff games (n=22) | 19 | 262 | 7.3% |
| Non-CFP bowl games (n=459) | 336 | 1,088 | 30.9% |

## Backtest Results (`research/harness.py`)

Exact output from `python3 research/harness.py research/draft-talent/feature.csv --out research/draft-talent/results.json`:

| Metric | Value |
|---|---:|
| `verdict` | **`none`** |
| `n_games` | 487 |
| `coverage` | 1.000 |
| `corr_with_ats_residual` | +0.0634 |
| `perm_p` | 0.1595 |
| `ats_n` | 481 |
| `ats_acc` | 0.5094 (245/481) |
| `ats_p` | 0.3577 |
| `top_tercile_n` | 160 |
| `top_tercile_ats_acc` | 0.5000 (80/160) |
| `top_tercile_p` | 0.5315 |
| `su_acc_model` | 0.6263 |
| `su_acc_spread_only` | 0.6263 |
| `su_acc_vegas_favorite` | 0.6263 |
| `logloss_model` | 0.64062 |
| `logloss_spread_only` | 0.64005 |
| `logloss_gain` | -0.00057 |
| `flips` | 8 |
| `flip_win_rate` | 0.5000 (4/8) |

### Pre-Registered Secondary Variants

All four secondary variants were evaluated with the same unmodified harness (cached in `data/variants.json`) to test sensitivity to opt-out filtering, lookahead, pick weighting, and top-168 truncation:

| Variant | Verdict | Corr (ATS) | Perm p | ATS Acc (n=481) | Top-33% ATS | Logloss Gain |
|---|---|---:|---:|---:|---:|---:|
| **Primary (`primary_active_value`)** | `none` | +0.0634 | 0.1595 | 0.5094 | 0.5000 | -0.00057 |
| Unadjusted following draft (`unadjusted_value`) | `none` | +0.0440 | 0.3337 | 0.4927 | 0.4875 | -0.00120 |
| Strictly pre-game trailing 3-yr (`trailing_3yr_pipeline`) | `none` | +0.0190 | 0.6756 | 0.4574 | 0.4500 | -0.00005 |
| Active drafted headcount (`active_count`) | `none` | +0.0499 | 0.2717 | 0.4844 | 0.4688 | +0.00015 |
| Top-168 active value (`top168_active_value`) | `none` | +0.0629 | 0.1597 | 0.5156 | 0.5000 | -0.00072 |

In-sample split for the primary feature: CFP games (n=22) show `r = +0.1508` vs non-CFP bowls (n=465) `r = +0.0595`.

## 2026–27 CFP Bracket (`current.json`)

Computed from Tankathon's top-168 2027 NFL Draft Big Board using the identical $\sum \ln(265 / \text{rank})$ formula (0 opt-outs assumed for CFP games). Trailing 3-year draft capital (2024–2026 NFL Drafts) is also included for context.

### First-Round Matchups

| Slot | Matchup (Home vs Away) | Home Val | Away Val | `x` (Home − Away) | Lens Favors |
|---|---|---:|---:|---:|---|
| R1A | BYU vs Indiana | 0.926 (1) | 9.484 (5) | -8.558 | **Indiana** |
| R1B | Tennessee vs Iowa | 6.201 (5) | 6.923 (4) | -0.722 | **Iowa** (narrow) |
| R1C | Texas vs Boise State | 15.575 (9) | 0.776 (1) | +14.799 | **Texas** |
| R1D | Miami vs Texas Tech | 10.072 (9) | 5.809 (6) | +4.262 | **Miami** |

### All 12 Bracket Teams

| Seed | Team | 2027 Projected Val | Top-168 Prospects | Top Prospect (Rank) | Trailing 3-Yr Val (2024–26) |
|---:|---|---:|---:|---|---:|
| 3 | Notre Dame | 19.706 | 10 | Leonard Moore, CB (#3) | 23.221 (19) |
| 5 | Texas | 15.575 | 9 | Colin Simmons, EDGE (#2) | 32.879 (29) |
| 1 | Georgia | 13.224 | 7 | Chris Cole, LB (#7) | 39.213 (29) |
| 7 | Miami | 10.072 | 9 | Darian Mensah, QB (#14) | 24.456 (20) |
| 9 | Indiana | 9.484 | 5 | Charlie Becker, WR (#5) | 13.196 (10) |
| 11 | Iowa | 6.923 | 4 | Trevor Lauck, OT (#17) | 10.352 (16) |
| 6 | Tennessee | 6.201 | 5 | Xavier Gilliam, DL (#11) | 11.597 (12) |
| 10 | Texas Tech | 5.809 | 6 | A.J. Holmes Jr., DL (#33) | 14.430 (13) |
| 2 | Utah | 4.900 | 3 | Zereoue Williams, OT (#16) | 9.703 (9) |
| 8 | BYU | 0.926 | 1 | LJ Martin, RB (#105) | 1.820 (3) |
| 12 | Boise State | 0.776 | 1 | Dylan Riley, RB (#122) | 4.960 (3) |
| 4 | Wake Forest | 0.000 | 0 | — | 2.051 (5) |

## Honest Interpretation

**Verdict: `none`.** Active NFL draft talent does not beat the closing Vegas bowl spread. While the sign is directionally positive (`r = +0.0634`, `50.94%` ATS) and adjusting for opt-outs clearly outperforms raw unadjusted draft talent (`r = +0.0440`, `49.27%` ATS, `-0.00120` logloss gain), the effect is small, statistically indistinguishable from noise (`perm_p = 0.1595`), flat in the top tercile (`50.00%`), and slightly hurts log loss (`-0.00057`).

The market-efficiency explanation is straightforward: by kickoff, bookmakers and bettors already know which rosters are loaded with NFL prospects and which stars have opted out, so that information is already baked into `spreadClose`.

## Caveats

1. **Lookahead in historical backtest:** Using the *following* April's NFL Draft order (`season + 1`) and bowl boxscore participation introduces mild lookahead (a player's bowl performance can move their draft stock, and boxscore absence catches in-game injuries/zero-stat games alongside pre-game opt-outs). Importantly, this bias works *in favor* of finding a signal — yet the feature still fails to clear `verdict = none`. When lookahead is eliminated completely via the trailing 3-year draft pipeline, correlation drops to `+0.0190` (`p = 0.6756`).
2. **Incomplete defensive boxscores pre-2023:** ESPN's summary API only includes defensive tackle tables starting in 2023, so defensive opt-outs are unobserved in 2014–2022, and offensive linemen are unobserved in all years.
3. **Current-bracket scale mismatch:** `current.json` uses Tankathon's top-168 2027 Big Board (the full public overall board) rather than all 257 picks; however, the `top168_active_value` historical variant behaves nearly identically to the full 257-pick primary (`r = +0.0629` vs `+0.0634`) because picks 169–257 carry minimal logarithmic weight.
