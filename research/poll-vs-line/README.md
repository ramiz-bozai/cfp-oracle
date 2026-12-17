# Poll vs. Line (`poll-vs-line`)

## Hypothesis

When AP and CFP voters rank a team much higher than the betting line implies, public perception overrates that team and it fails to cover the closing spread. Equivalently, when the betting market rates a team meaningfully stronger than voters do, that team is underrated by the polls and should cover.

## Data Sources

All rankings were fetched from ESPN's public College Football Rankings API (`https://site.api.espn.com/apis/site/v2/sports/football/college-football/rankings`) and cached as raw JSON in `research/poll-vs-line/data/` for reproducibility (`build.py` regenerates `feature.csv` and `current.json` directly from the cached files).

- **Seasons 2014–2019, 2021–2025, and 2026**: Final regular-season week (`seasontypes=2`, Selection Sunday in early December, strictly prior to every bowl and playoff game). Includes both the **AP Top 25 + Others Receiving Votes** (exact vote points) and the **CFP Top 25**.
- **Season 2020 (COVID-shifted calendar)**: ESPN's `seasontypes=3&weeks=1` contains the Selection Sunday CFP Top 25 dated `2020-12-20T08:00Z` (after conference championship games and before the first bowl on `2020-12-21T19:30Z`), whereas ESPN's `seasontypes=3&weeks=1` AP poll is the post-bowl final (`2021-01-12`). To preserve strict zero-lookahead, 2020 uses `seasontypes=3&weeks=1` for CFP (`2020-12-20`) and `seasontypes=2&weeks=16` for AP (`2020-12-13`, one week earlier, strictly pre-bowl).
- **Spreads & game metadata**: `src/data/history.json` (487 bowl and playoff games, 2014–2025) and `src/data/seed.json` (2026–27 CFP first-round DraftKings spreads).

## Coverage

- **298 / 487 games (61.2%)** have at least one team ranked in the CFP Top 25, AP Top 25, or AP Others Receiving Votes.
- The remaining **189 games (38.8%)** are unranked-vs.-unranked matchups where neither team received a single AP vote or CFP rank; `x` is left blank because the polls contain no relative strength information for those games.

## Feature Definition

Pre-registered primary specification (no outcome fitting):

1. **Normalized AP vote share**: For each team \(i\) in season \(t\),
   \[
   s_{\text{AP}}(i) = \frac{\text{AP points}_i}{\max_j \text{AP points}_j} \in [0, 1]
   \]
   (0 if unranked with no votes). Normalizing by the #1 team's points removes slight year-to-year changes in voter panel size and smoothly incorporates "Others Receiving Votes" without an arbitrary unranked cutoff.
2. **CFP score**:
   \[
   s_{\text{CFP}}(i) = \begin{cases} \frac{26 - r_{\text{CFP}}(i)}{25} & \text{if } r_{\text{CFP}}(i) \in \{1, \dots, 25\} \\ 0 & \text{otherwise} \end{cases}
   \]
   Empirically on CFP-ranked teams, \(s_{\text{AP}}\) (mean 0.515) and \(s_{\text{CFP}}\) (mean 0.522) sit on the same \([0, 1]\) scale.
3. **Consensus poll rating**: \(s(i) = \tfrac{1}{2}\bigl(s_{\text{AP}}(i) + s_{\text{CFP}}(i)\bigr)\).
4. **Poll-implied neutral edge (home, in points)**:
   \[
   \text{poll\_edge\_home} = 18.0 \times \bigl(s(\text{home}) - s(\text{away})\bigr)
   \]
   where 18.0 pts per 1.0 poll unit corresponds to the natural CFB neutral-site spread scale (#1 vs. unranked \(\approx\) 18 pts; pre-game regression of neutral-adjusted `spreadClose` on \(s(\text{home}) - s(\text{away})\) yields 18.37 pts with zero outcome information used).
5. **Market neutral edge (home, in points)**:
   \[
   \text{market\_edge\_home} = -\text{spreadClose} - \begin{cases} 0 & \text{if neutral} \\ 2.5 & \text{if not neutral} \end{cases}
   \]
6. **Feature `x`** (signed so **positive favors HOME**):
   \[
   x = \text{market\_edge\_home} - \text{poll\_edge\_home}
   \]
   - \(x < 0\): Polls rate the home team higher than the betting line implies (home overrated by voters) \(\Rightarrow\) lens favors **away**.
   - \(x > 0\): Betting line rates the home team higher than polls imply (away overrated by voters) \(\Rightarrow\) lens favors **home**.

## Harness Results

Output of `python3 research/harness.py research/poll-vs-line/feature.csv --out research/poll-vs-line/results.json`:

| Metric | Value |
|---|---|
| `n_games` | 487 |
| `coverage` | 0.612 (298 / 487) |
| `corr_with_ats_residual` | 0.0616 |
| `perm_p` | 0.2907 |
| `ats_n` | 481 |
| `ats_acc` | 0.4678 |
| `ats_p` | 0.9278 |
| `top_tercile_n` | 160 |
| `top_tercile_ats_acc` | 0.4625 |
| `top_tercile_p` | 0.8480 |
| `su_acc_model` | 0.6222 |
| `su_acc_spread_only` | 0.6263 |
| `su_acc_vegas_favorite` | 0.6263 |
| `logloss_model` | 0.64151 |
| `logloss_spread_only` | 0.64005 |
| `logloss_gain` | -0.00146 |
| `flips` | 2 |
| `flip_win_rate` | 0.0 |
| **`verdict`** | **`none`** |

### Sensitivity Checks (Reported for Transparency)

All variants tested alongside the pre-registered primary reach the same conclusion (no ATS or log-loss edge):

| Specification | Coverage | Corr w/ ATS | `perm_p` | Harness ATS Acc (`n`) | Top-Tercile ATS | Log-Loss Gain | Direct Sign Acc (covered non-push) | Verdict |
|---|---|---|---|---|---|---|---|---|
| **Primary (AP+CFP consensus, \(\ge 1\) ranked/RV)** | **0.612** | **0.0616** | **0.2907** | **0.4678 (481)** | **0.4625** | **-0.00146** | **141/296 (0.4764)** | **`none`** |
| Variant A: AP-only (\(\ge 1\) ranked/RV) | 0.612 | 0.0654 | 0.2634 | 0.4657 (481) | 0.4750 | -0.00159 | 141/296 (0.4764) | `none` |
| Variant B: Top-25 rank gap (unranked = 30) | 0.444 | 0.0788 | 0.2452 | 0.4802 (481) | 0.4625 | -0.00165 | 108/215 (0.5023) | `insufficient-data` |
| Variant C: All 487 games (unranked-vs.-unranked `poll_edge = 0`) | 1.000 | 0.0214 | 0.6293 | 0.4699 (481) | 0.4688 | -0.00048 | 227/479 (0.4739) | `none` |

## 2026–27 First-Round Take (`current.json`)

Using the `2026-12-06` AP/CFP rankings and DraftKings spreads from `src/data/seed.json` (all four R1 games are campus-host games, `neutral = false`, HFA = 2.5 pts):

| Slot | Matchup (Home vs. Away) | Home Spread | Market Neutral Edge (Home) | Poll-Implied Edge (Home) | `x` | Lens Favors |
|---|---|---|---|---|---|---|
| R1A | BYU (#8 CFP / #10 AP) vs. Indiana (#9 CFP / #8 AP) | +1.5 | -4.00 | -0.28 | -3.72 | **Indiana** |
| R1B | Tennessee (#6 CFP / #7 AP) vs. Iowa (#11 CFP / #11 AP) | -4.5 | +2.00 | +3.23 | -1.23 | **Iowa** |
| R1C | Texas (#5 CFP / #5 AP) vs. Boise State (UR CFP / #21 AP) | -18.5 | +16.00 | +13.17 | +2.83 | **Texas** |
| R1D | Miami (#7 CFP / #6 AP) vs. Texas Tech (#10 CFP / #9 AP) | -8.5 | +6.00 | +1.94 | +4.06 | **Miami** |

Because the historical backtest verdict is **`none`**, these 2026–27 leans should be treated as descriptive poll-vs.-market discrepancies rather than actionable betting edges.

## Interpretation & Caveats

- **Honest verdict (`none`)**: The correlation with ATS residuals (`+0.0616`) has the hypothesized sign, but it is statistically indistinguishable from noise (`perm_p = 0.2907`), loses against the closing spread (`46.78%` overall, `46.25%` in the top tercile), and slightly worsens straight-up log loss (`-0.00146`). The closing Vegas line already prices in public poll bias before kickoff.
- **Closing vs. opening line**: `history.json` only has closing spreads (`spreadClose`) for the full sample (`spreadOpen` is null). It is possible a poll-vs.-line discrepancy has more signal against opening lines before sharp money adjusts them, which cannot be tested with this dataset.
- **Harness missing-value imputation**: In `research/harness.py`, games with blank `x` are imputed to the training-set mean `mx`, which gives them a tiny non-zero centered score `z(g) - mz` and includes them in `ats_n = 481`. Evaluating direct sign accuracy strictly on the 296 non-push covered games gives `141/296 = 47.64%`, confirming the same null result.
- **2020 AP timing**: 2020 AP rankings are from `2020-12-13` (pre-conference-championships) while 2020 CFP rankings are from `2020-12-20` (Selection Sunday). Both are strictly pre-bowl.
