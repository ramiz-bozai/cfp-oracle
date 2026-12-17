# Recruiting Talent (`recruiting-talent`)

## Hypothesis

Teams with more blue-chip recruiting talent outperform the closing spread in bowl and playoff games because raw roster talent wins when postseason motivation evens out.

## Data Sources & Coverage

- **Source:** 247Sports Composite Team Recruiting Rankings (`https://247sports.com/season/{year}-football/CompositeTeamRankings/`), high-school recruiting class composite, for all 16 recruiting classes **2011–2026**.
- **Caching & Reproducibility:** Raw parsed per-year rankings (137–241 teams per year) are cached in `research/recruiting-talent/data/247_composite_{year}.json` via `research/recruiting-talent/collect.py`. `research/recruiting-talent/build.py` builds `feature.csv` and `current.json` strictly from those cached files and `src/data/history.json`.
- **No Lookahead:** For a bowl game in season \(S\) (played Dec \(S\) / Jan \(S+1\)), only recruiting classes \(S-3, S-2, S-1, S\) are used. Class \(S\) signs on National Signing Day in February of year \(S\) (~10 months before December bowl games), so 100% of inputs were public well before kickoff.
- **Coverage:** **487 / 487 games (100.0%)** across seasons 2014–2025, and **12 / 12 teams (100.0%)** in the 2026–27 CFP bracket.
  - Across all 3,896 team-class lookups in `history.json` (487 games × 2 teams × 4 classes), 3,891 (99.87%) are present.
  - Five single-class entries are absent for structural reasons: **UAB 2015** (program disbanded for 2015–2016; affects 2 games in 2017–2018), **Howard 2020** (FCS program in the 2023 Celebration Bowl), **Delaware 2022** (FCS-to-FBS transition in 2025), and **Kennesaw State 2022** (FCS-to-FBS transition in 2024). In those 5 cases the team's 3 available classes are averaged. Restricting strictly to games with all 4 classes for both teams (482 / 487 = 99.0%) produces an identical result (see sensitivity table below).

## Exact Feature Definition (Pre-Registered Primary)

For each team \(i\) in season \(S\), let \(\text{pts4}(i, S)\) be the arithmetic mean of its 247Sports Composite Team Recruiting Ranking **points** across the four active scholarship cohorts \(S-3, S-2, S-1, S\) (requiring at least 3 of 4 classes). The game feature is:

$$x = \text{pts4}(\text{home}, S) - \text{pts4}(\text{away}, S)$$

Signed so that **positive \(x\) favors the home team**.

**Why Composite points over 4 classes (chosen up front):**
1. The 4-class window \(S-3 \dots S\) matches the four scholarship cohorts on campus during season \(S\) and is available consistently from 2011–2026 (unlike 247Sports' Team Talent Composite, which begins in 2015 and omits 2014).
2. Composite **points** use a Gaussian-weighted sum of recruit ratings, so 5★ and 4★ blue-chips dominate the score while still differentiating mid-tier and G5 programs continuously. By contrast, ordinal class rank compresses large talent gaps at the top, and blue-chip ratio (`(5★+4★)/commits`) clips at `0.0` for most G5 programs.

## Harness Results (`results.json`)

Executed unmodified via `python3 research/harness.py research/recruiting-talent/feature.csv --out research/recruiting-talent/results.json`:

| Metric | Value |
|---|---|
| Verdict | **`none`** |
| Games (`n_games`) | 487 |
| Coverage (`coverage`) | 1.000 |
| Correlation with ATS residual (`corr_with_ats_residual`) | +0.0270 |
| Permutation p-value (`perm_p`) | 0.5514 |
| ATS picks (`ats_n`) | 481 |
| ATS accuracy (`ats_acc`) | 0.4595 (221 / 481) |
| ATS binomial p-value (`ats_p`) | 0.9660 |
| Top-tercile ATS accuracy (`top_tercile_ats_acc`) | 0.4437 (71 / 160; `p = 0.9336`) |
| Straight-up accuracy — model (`su_acc_model`) | 0.6304 |
| Straight-up accuracy — spread only (`su_acc_spread_only`) | 0.6263 |
| Straight-up accuracy — Vegas favorite (`su_acc_vegas_favorite`) | 0.6263 |
| Log loss — model (`logloss_model`) | 0.64037 |
| Log loss — spread only (`logloss_spread_only`) | 0.64005 |
| Log loss gain (`logloss_gain`) | -0.00032 |
| SU flips vs spread-only (`flips`) | 18 |
| Flip win rate (`flip_win_rate`) | 0.5556 (10 / 18) |

### Sensitivity Checks (Reported for Transparency; Primary Unchanged)

None of the natural alternative specifications of the same 4-year recruiting data find an edge either:

| Variant | Coverage | Corr (ATS) | `perm_p` | ATS Acc (`n`) | Top Tercile ATS | LogLoss Gain | Verdict |
|---|---:|---:|---:|---:|---:|---:|---|
| **Primary: 4-yr avg Composite points** | 1.000 | +0.0270 | 0.5514 | 0.4595 (481) | 0.4437 | -0.00032 | `none` |
| 4-yr blue-chip ratio (`(5★+4★)/commits`) | 1.000 | +0.0466 | 0.3069 | 0.4615 (481) | 0.4813 | -0.00088 | `none` |
| 4-yr avg Composite recruit rating | 1.000 | +0.0360 | 0.4254 | 0.4761 (481) | 0.4250 | -0.00199 | `none` |
| 4-yr avg class rank (negated) | 1.000 | +0.0049 | 0.9185 | 0.4574 (481) | 0.3875 | -0.00003 | `none` |
| Strict 4-of-4 classes only (`pts4`) | 0.990 | +0.0230 | 0.6026 | 0.4574 (481) | 0.4437 | -0.00035 | `none` |

## Honest Interpretation

**Recruiting talent has no measurable predictive edge against the closing spread (`verdict: none`).**

The mechanism is straightforward:
- Recruiting talent genuinely predicts game outcomes (`corr(x, actual margin) = +0.1664`), **but the betting market already prices it in** (`corr(x, -spreadClose) = +0.3572`).
- Once you condition on the closing spread, the residual correlation collapses to `+0.0270` (`perm_p = 0.5514`), log loss worsens slightly (`-0.00032`), and out-of-sample ATS accuracy is `45.95%` (with the largest talent-gap tercile at `44.37%`).
- Even restricting to the 22 CFP games in `history.json` (where bowl opt-outs and motivation gaps are minimal), the correlation with the ATS residual is `-0.0648` (though the raw sign favored the covering side in 14/22 = 63.6% of games, which is well within coin-flip variance at \(n=22\)).
- Across non-CFP bowls, higher-recruiting programs often suffer more NFL Draft opt-outs and transfer portal departures, undercutting the premise that motivation evens out.

As an **unanchored** (non-Vegas) lens, recruiting talent is a meaningful structural baseline, but as an incremental edge over the Vegas closing line it adds no signal.

## 2026–27 CFP Bracket (`current.json`)

Using recruiting classes **2023–2026** for all 12 bracket teams:

| Seed | Team | 4-Yr Avg Points (`pts4`) | 4-Yr Avg Rank | 4-Yr Blue-Chip Ratio |
|---:|---|---:|---:|---:|
| 1 | Georgia | 307.46 | 3.00 | 81.0% (94/116) |
| 5 | Texas | 300.97 | 4.00 | 74.5% (73/98) |
| 7 | Miami | 279.73 | 8.50 | 63.6% (68/107) |
| 3 | Notre Dame | 279.45 | 9.50 | 62.6% (62/99) |
| 6 | Tennessee | 278.23 | 10.75 | 58.3% (60/103) |
| 10 | Texas Tech | 227.46 | 30.50 | 27.5% (25/91) |
| 2 | Utah | 214.94 | 36.25 | 16.9% (14/83) |
| 11 | Iowa | 214.15 | 35.25 | 25.6% (20/78) |
| 8 | BYU | 209.53 | 40.75 | 14.9% (14/94) |
| 4 | Wake Forest | 199.37 | 52.25 | 3.9% (4/102) |
| 9 | Indiana | 196.66 | 53.25 | 11.4% (9/79) |
| 12 | Boise State | 190.15 | 60.75 | 2.8% (3/106) |

### First-Round Matchups

| Slot | Matchup (Home vs Away) | Home `pts4` | Away `pts4` | `x` (`home - away`) | Lens Favors |
|---|---|---:|---:|---:|---|
| R1A | BYU vs Indiana | 209.53 | 196.66 | +12.88 | **BYU** (slight) |
| R1B | Tennessee vs Iowa | 278.23 | 214.15 | +64.08 | **Tennessee** (large) |
| R1C | Texas vs Boise State | 300.97 | 190.15 | +110.82 | **Texas** (massive) |
| R1D | Miami vs Texas Tech | 279.73 | 227.46 | +52.27 | **Miami** (large) |

All four campus hosts have higher 4-year high-school recruiting talent than their opponents, with massive blue-chip gaps for Texas, Tennessee, and Miami, and a modest edge for BYU over Indiana.

## Caveats

1. **Transfer Portal & NIL Era (2021–2026):** High-school recruiting class points do not capture transfer-portal acquisitions or outgoing portal attrition. In the 2026–27 bracket, this most notably understates portal-built rosters like **Indiana** and **Texas Tech** relative to traditional high-school recruiters.
2. **Bowl Opt-Outs:** In non-CFP bowls (465 of the 487 historical games), blue-chip NFL prospects disproportionately sit out, meaning a program's 4-year recruiting score can overstate the talent actually taking the field.
3. **Class Size Effects:** 247Sports Composite points reward both quality and class size (up to ~25–30 signees via Gaussian decay), though checking size-independent `avg_rating4` and `blue_chip_ratio4` yielded the same `none` verdict.
4. **Data Scope:** Historical recruiting rankings were collected from 247Sports' public Composite Team Rankings pages as of Dec 2026; 247Sports freezes historical class scores after each signing cycle, so retroactive lookahead is not a concern.
