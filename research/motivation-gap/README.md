# Motivation Gap (`motivation-gap`)

## Hypothesis

Favorites disappointed to be in their bowl (high preseason expectations, missed CFP) underperform the closing spread, while underdogs happy to be there (overachieved preseason expectations, rarer recent bowl appearances) outperform.

## Data Sources & Pre-Game Verification

All data was collected from public ESPN college football APIs and cached under `research/motivation-gap/data/` by `research/motivation-gap/build.py`:

1. **Preseason & Final Pre-Bowl AP Top 25 (2014–2026)** — `https://site.api.espn.com/apis/site/v2/sports/football/college-football/rankings` (`ap_rankings_2014_2026.json`):
   - Preseason poll: August (`seasontypes=1&weeks=1` for 2025–2026; `seasontypes=2&weeks=1` for 2014–2024).
   - Final pre-bowl poll: early December Selection Sunday / final regular-season week (`seasontypes=2`, latest available week 15–16). Every dated pre-bowl poll is verified in code to strictly predate the earliest bowl kickoff of that season (no lookahead). For 2014, where ESPN omits the poll timestamp, Week 16 Top 5 (`#1 Alabama, #2 FSU, #3 Oregon, #4 Baylor, #5 Ohio State`) was verified to be the pre-bowl poll. For 2020, Week 16 (`2020-12-13`) is used because `seasontypes=3&weeks=1` AP is post-bowl (`2021-01-12`).
2. **Historical FBS Bowl Appearances (2009–2025)** — `https://site.api.espn.com/apis/site/v2/sports/football/college-football/scoreboard?dates=<yr>&seasontype=3&week=1&groups=80&limit=100` (`bowl_appearances_2009_2025.json`), filtered to completed games only (excluding canceled COVID bowls) and unioned with `src/data/history.json` participants for 2014–2025. Fetching back to 2009 provides a full 5-year lookback for 2014 games.

## Coverage

- **487 / 487 games (100.0%)** in `src/data/history.json` (2014–2025).
- **12 / 12 teams (100.0%)** in the 2026–27 CFP bracket (`src/lib/bracket.ts`).

## Exact Feature Definition (Pre-Registered Primary Specification)

Chosen up front before running any backtest. For team \(t\) in season \(s\) playing game \(g\):

- Convert AP Top 25 rank to a bounded score: \(\text{AP\_score}(\text{rank}) = \max(0, 26 - \text{rank})\) for ranks 1–25, and \(0\) if unranked.
- **Expectation Delta** (`exp_delta` \(\in [-1, +1]\)):
  \[\text{exp\_delta}(t, s) = \frac{\text{AP\_score}_{\text{prebowl}}(t, s) - \text{AP\_score}_{\text{preseason}}(t, s)}{25}\]
- **Bowl Novelty / Hunger** (`bowl_hunger` \(\in [0, 1]\)):
  \[\text{bowl\_hunger}(t, s) = \frac{5 - \text{prior\_5yr\_bowls}(t, s)}{5}\]
  where \(\text{prior\_5yr\_bowls}(t, s) \in \{0, \dots, 5\}\) counts seasons in \(\{s-5, \dots, s-1\}\) in which team \(t\) played in a completed FBS bowl/CFP game.
- **Consolation Bowl Penalty** (`consolation_penalty` \(\in [0, 1]\)):
  \[\text{consolation\_penalty}(t, s, g) = \begin{cases} \text{AP\_score}_{\text{preseason}}(t, s) / 25 & \text{if } g \text{ is not a CFP game } (\texttt{cfp} = \texttt{null}) \\ 0 & \text{if } g \text{ is a CFP game} \end{cases}\]
- **Team Motivation**:
  \[\text{motivation}(t, s, g) = \text{exp\_delta}(t, s) + \text{bowl\_hunger}(t, s) - \text{consolation\_penalty}(t, s, g)\]
- **Game Feature** (positive favors HOME):
  \[x = \text{motivation}(\text{home}) - \text{motivation}(\text{away})\]

## Harness Results (`results.json`)

Run unmodified via `python3 research/harness.py research/motivation-gap/feature.csv --out research/motivation-gap/results.json`:

| Metric | Value |
|---|---|
| `verdict` | **`none`** |
| `n_games` | 487 |
| `coverage` | 1.000 |
| `corr_with_ats_residual` | -0.0206 |
| `perm_p` | 0.6548 |
| `ats_n` | 481 |
| `ats_acc` | 0.4719 (p = 0.8992) |
| `top_tercile_n` | 160 |
| `top_tercile_ats_acc` | 0.4938 (p = 0.5937) |
| `su_acc_model` | 0.6222 |
| `su_acc_spread_only` | 0.6263 |
| `su_acc_vegas_favorite` | 0.6263 |
| `logloss_model` | 0.64209 |
| `logloss_spread_only` | 0.64005 |
| `logloss_gain` | -0.00204 |
| `flips` | 2 (win rate 0.0000) |

### Diagnostic Ablations (Sub-Components)

To verify that no single component was masked by the composite, each sub-component was also evaluated through `harness.py` (pre-registered primary remains `feature.csv`):

| Variant | `corr` | `perm_p` | `ats_acc` (`ats_n`) | `top_tercile_ats_acc` | `logloss_gain` | `flips` | `verdict` |
|---|---:|---:|---:|---:|---:|---:|---|
| `primary` (`exp_delta + bowl_hunger - consolation`) | -0.0206 | 0.6548 | 0.4719 (481) | 0.4938 | -0.00204 | 2 | `none` |
| `exp_delta_only` | -0.0357 | 0.4291 | 0.4927 (481) | 0.5125 | -0.00244 | 3 | `none` |
| `bowl_hunger_only` | +0.0145 | 0.7466 | 0.5073 (481) | 0.5062 | -0.00170 | 6 | `none` |
| `consolation_only` (`-consolation_penalty`) | -0.0341 | 0.4574 | 0.4969 (481) | 0.4938 | -0.00287 | 0 | `none` |
| `exp_plus_hunger` | -0.0110 | 0.8015 | 0.4595 (481) | 0.4938 | -0.00166 | 2 | `none` |

## 2026–27 CFP Bracket (`current.json`)

Because all 12 bracket teams qualified for the CFP, `consolation_penalty = 0` for every team; motivation is driven by `exp_delta` (Dec 6 pre-bowl AP rank vs Aug 17 preseason AP rank) plus `bowl_hunger` (2021–2025 bowl appearances).

| Seed | Team | Preseason AP | Pre-Bowl AP | `exp_delta` | Prior 5yr Bowls | `bowl_hunger` | `motivation` |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | Georgia | 3 | 1 | +0.08 | 5 | 0.00 | +0.08 |
| 2 | Utah | 21 | 2 | +0.76 | 4 | 0.20 | +0.96 |
| 3 | Notre Dame | 4 | 3 | +0.04 | 4 | 0.20 | +0.24 |
| 4 | Wake Forest | NR | 4 | +0.88 | 3 | 0.40 | +1.28 |
| 5 | Texas | 5 | 5 | 0.00 | 4 | 0.20 | +0.20 |
| 6 | Tennessee | 20 | 7 | +0.52 | 5 | 0.00 | +0.52 |
| 7 | Miami | 7 | 6 | +0.04 | 3 | 0.40 | +0.44 |
| 8 | BYU | 14 | 10 | +0.16 | 4 | 0.20 | +0.36 |
| 9 | Indiana | 6 | 8 | -0.08 | 2 | 0.60 | +0.52 |
| 10 | Texas Tech | 12 | 9 | +0.12 | 5 | 0.00 | +0.12 |
| 11 | Iowa | 22 | 11 | +0.44 | 5 | 0.00 | +0.44 |
| 12 | Boise State | NR | 21 | +0.20 | 4 | 0.20 | +0.40 |

**First-Round Matchups** (`x = home - away`, positive favors campus host):

| Slot | Matchup (Home vs Away) | Closing/Current Spread | `x` | Lens Favors |
|---|---|---:|---:|---|
| R1A | BYU vs Indiana | BYU +1.5 | -0.16 | **Indiana** (fewer recent bowls: 2 vs 4) |
| R1B | Tennessee vs Iowa | TENN -4.5 | +0.08 | **Tennessee** (bigger AP jump: #20→#7 vs #22→#11) |
| R1C | Texas vs Boise State | TEX -18.5 | -0.20 | **Boise State** (unranked→#21 vs flat #5→#5) |
| R1D | Miami vs Texas Tech | MIA -8.5 | +0.32 | **Miami** (fewer recent bowls: 3 vs 5) |

## Honest Interpretation

The Motivation Gap lens produces a clear **`none`** verdict. Neither the pre-registered composite nor any individual sub-component beats the closing Vegas spread or improves straight-up log-loss out of sample:

- The feature does correlate with `spreadClose` (`r = +0.2692`), confirming it successfully flags hungry underdogs versus high-expectation favorites.
- However, its linear correlation with the ATS point-margin residual is effectively zero (`r = -0.0206`, permutation `p = 0.6548`), both in non-CFP bowls (`r = -0.0262`, `n = 465`) and across eras (2014–2020: `r = -0.0529`; 2021–2025 portal/NIL era: `r = +0.0196`).
- Because the OLS slope in leave-one-season-out CV is slightly negative, the harness bets *against* the feature and hits 47.19% ATS (note: even an unfitted direct-sign rule picking the higher-motivation side hits 234/436 = 53.67% on non-zero games, one-sided binomial `p = 0.068`, but fails to translate into margin correlation, top-tercile accuracy, or log-loss improvement).
- The most likely explanation is market efficiency: preseason rank, bowl tier, and program bowl history are public weeks before kickoff and are already priced into the **closing** line.

## Caveats

1. **Closing vs. Opening Line**: `harness.py` benchmarks against `spreadClose`. Any motivation edge that existed at bowl-selection open may already be priced out by kickoff (and public opt-out / transfer-portal news moves lines sharply between open and close).
2. **Coarse Motivation Proxies**: Preseason/pre-bowl AP ranks and 5-year bowl counts do not directly measure modern opt-outs, NFL draft declarations, coaching departures, or transfer-portal entries, which are the sharpest concrete mechanisms of bowl letdown in the 2021–2025 era.
3. **Top-25 Truncation**: Unranked teams all receive `AP_score = 0`, so expectation shifts among teams ranked 26–60 are not captured.
4. **CFP Context**: For the 2026–27 CFP bracket, every team made the playoff (`consolation_penalty = 0`), whereas 465 of the 487 historical games are non-CFP bowls.
