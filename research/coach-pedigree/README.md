# Coach Pedigree (`coach-pedigree`)

## Hypothesis

Head coaches with stronger career FBS bowl and playoff records strictly before a postseason game outperform the Vegas closing spread.

## Verdict

**`none`** — Pre-game career bowl/postseason win rate shows no measurable predictive edge over the closing line across 2014–2025 bowl and playoff games (49.27% ATS across 481 picks, permutation \(p = 0.4176\), log-loss gain \(-0.00331\)).

## Data Sources & Zero-Lookahead Protocol

All data is collected from public sources and cached under `research/coach-pedigree/data/`:

1. **Bowl game head coaches (`collect_bowls.py` -> `data/wiki_bowls_raw.json`, `data/matched_games.json`):**
   - Wikipedia season bowl overview pages (`2014–15 NCAA football bowl games` through `2025–26 NCAA football bowl games`) and 535 individual bowl/CFP articles.
   - Extracts the actual head coach who coached each team in the bowl game from `{{Infobox NCAA football yearly game}}` / `{{NCAAFootballYearlyGameHeader}}` / `{{Infobox college football game}}`, explicitly capturing **interim head coaches** (61 games had at least one interim head coach; 4 had two).
   - For the 8 CFP First Round games (4 in 2024, 4 in 2025) that lack standalone Wikipedia game infobox articles, coaches are verified from the Wikipedia team season pages and CFP articles (including Pete Golding coaching Ole Miss throughout the 2025 CFP).
2. **Career FBS bowl/CFP records (`collect_coaches.py` -> `data/wiki_coaches_raw.json`, `data/coach_histories.json`):**
   - Wikipedia articles for all 292 unique canonical head coaches (resolved via Wikipedia redirect normalization).
   - Parses `{{CFB Yearly Record Subhead}}` and `{{CFB Yearly Record Entry}}` tables, retaining **FBS bowl and CFP playoff games only** (excluding FCS, Division II, Division III, and NAIA playoffs, as well as conference championship games and cancelled bowls).
   - Multi-game CFP postseasons (where Wikipedia embeds 2nd/3rd/4th outcomes inside `bowlname`) are parsed and cross-validated against `src/data/history.json`: **0 out of 292 coaches** show a 2014–2025 cross-validation discrepancy.
3. **Strict no-lookahead construction (`build_feature.py` -> `feature.csv`):**
   - For a game in season \(S\) with kickoff timestamp \(t\), each coach's pre-game record \((W, L, T)\) sums:
     1. All FBS bowl/CFP results from strictly prior seasons (\(\text{year} < S\)) in `coach_histories.json`.
     2. Any same-season CFP games in `history.json` coached by that coach with strictly earlier kickoff timestamp (\(\text{date} < t\)).
4. **2026–27 bracket verification (`build_current.py` -> `current.json`):**
   - Verified current December 2026 head coaches for all 12 CFP teams using both the ESPN 2026 team coaches API (`sports.core.api.espn.com/.../seasons/2026/teams/<id>/coaches`) and Wikipedia 2026 team season pages (capturing Morgan Scalley at Utah and interim HC Justin Kramer for Wake Forest in the CFP).

## Coverage

- **482 / 487 games (99.0%)** in `src/data/history.json` — **100.0% of all 482 played games**.
- The 5 blank entries (`401256193`, `401256198`, `401331217`, `401331220`, `401331225`) are 2020–2021 bowl games cancelled due to COVID-19 (recorded as 0–0 in `history.json`) that were never played.
- 291 unique head coaches appear across the 482 played games.

## Feature Definition (Pre-Registered Primary Specification)

Raw bowl win percentage \(W / N\) is undefined for first-time bowl coaches and interim coaches (\(N = 0\)) and extremely noisy for small samples (e.g., 1–0 = 1.000). Net wins \(W - L\) is heavily skewed by extreme-tenure outliers.

We pre-registered the **Empirical Bayes (Beta-Binomial) shrunk career FBS bowl win rate** with a symmetric \(\text{Beta}(3, 3)\) prior centered at \(0.500\) (equivalent to 6 pseudo-games at .500):

\[
\hat{p}_i = \frac{W_i + 0.5 T_i + 3}{W_i + L_i + T_i + 6}
\]

The game-level feature, signed so that **positive \(x\) favors the HOME team**, is:

\[
x = \hat{p}_{\text{home}} - \hat{p}_{\text{away}}
\]

Observed range across 482 played games: \([-0.3426, +0.3492]\), mean \(+0.0006\).

## Backtest Results (`results.json`)

Exact output from `python3 research/harness.py research/coach-pedigree/feature.csv --out research/coach-pedigree/results.json`:

| Metric | Value |
|---|---|
| Games (`n_games`) | 487 |
| Coverage (`coverage`) | 0.990 (482/487) |
| Correlation with ATS residual (`corr_with_ats_residual`) | +0.0365 |
| Permutation p-value (`perm_p`) | 0.4176 |
| ATS picks (`ats_n`) | 481 |
| ATS accuracy (`ats_acc`) | 0.4927 (49.27%) |
| ATS one-sided binomial p (`ats_p`) | 0.6423 |
| Top-tercile ATS (`top_tercile_ats_acc`, n=160) | 0.4562 (45.62%, p=0.8822) |
| SU accuracy — model (`su_acc_model`) | 0.6263 |
| SU accuracy — spread only (`su_acc_spread_only`) | 0.6263 |
| SU accuracy — Vegas favorite (`su_acc_vegas_favorite`) | 0.6263 |
| Log-loss — model (`logloss_model`) | 0.64336 |
| Log-loss — spread only (`logloss_spread_only`) | 0.64005 |
| Log-loss gain (`logloss_gain`) | -0.00331 |
| Flips vs spread-only (`flips` / `flip_win_rate`) | 4 (0.5000) |
| **Verdict** | **`none`** |

### Secondary Diagnostic Variants (Reported for Transparency)

To check whether the null result was an artifact of functional form, we also evaluated three secondary specifications in `build_feature.py` (never replacing the pre-registered primary feature):

| Variant | Formula (Home − Away) | Corr w/ ATS | Perm p | ATS Acc (n=481) | Top-Tercile ATS | Log-Loss Gain | Verdict |
|---|---|---|---|---|---|---|---|
| **Primary (EB Beta(3,3))** | \(\hat{p}_h - \hat{p}_a\) | +0.0365 | 0.4176 | 49.27% | 45.62% | -0.00331 | `none` |
| Net bowl wins | \((W_h - L_h) - (W_a - L_a)\) | +0.0035 | 0.9380 | 43.45% | 39.37% | -0.00226 | `none` |
| Log bowl experience | \(\ln(1+N_h) - \ln(1+N_a)\) | +0.0537 | 0.2449 | 55.72% | 50.62% | +0.00256 | `none` |
| Interim coach indicator | \(\mathbb{I}(\text{away interim}) - \mathbb{I}(\text{home interim})\) | +0.1021 | 0.0245 | 52.60% | 56.25% | +0.00261 | `weak` |

## Interpretation

1. **Career bowl winning pedigree does not beat the closing line.** Both the Empirical Bayes bowl win rate (+0.0365, \(p = 0.4176\)) and raw net bowl wins (+0.0035, \(p = 0.9380\)) are indistinguishable from noise against closing spreads. In fact, in the strongest-signal tercile of the primary feature, backing the higher-pedigree coach went **45.6% ATS** (73–87) — consistent with public/market over-weighting of brand-name coaches' historical bowl resumes.
2. **Where a modest signal actually lives: coaching continuity (avoiding interims).** The secondary diagnostic shows that an **interim head coach** indicator correlates with the ATS residual at \(r = +0.1021\) (\(p = 0.0245\), `verdict: weak`). Teams coached by an interim head coach often suffer concurrent opt-outs, transfer-portal exits, and staff disruption between the regular season and bowl game. That is a distinct coaching-stability / disruption lens rather than "winning bowl pedigree."

## 2026–27 CFP Bracket (`current.json`)

Computed strictly prior to the 2026–27 CFP (as of December 17, 2026):

| Seed | Team | Head Coach | Pre-Game Bowl W-L | EB \(\hat{p}\) |
|---:|---|---|---:|---:|
| 1 | Georgia | Kirby Smart | 9–4 | 0.6316 |
| 2 | Utah | Morgan Scalley | 1–0 | 0.5714 |
| 3 | Notre Dame | Marcus Freeman | 5–2 | 0.6154 |
| 4 | Wake Forest | Justin Kramer (Interim) | 0–0 | 0.5000 |
| 5 | Texas | Steve Sarkisian | 5–5 | 0.5000 |
| 6 | Tennessee | Josh Heupel | 3–5 | 0.4286 |
| 7 | Miami | Mario Cristobal | 6–6 | 0.5000 |
| 8 | BYU | Kalani Sitake | 6–2 | 0.6429 |
| 9 | Indiana | Curt Cignetti | 3–1 | 0.6000 |
| 10 | Texas Tech | Joey McGuire | 2–2 | 0.5000 |
| 11 | Iowa | Kirk Ferentz | 11–11 | 0.5000 |
| 12 | Boise State | Spencer Danielson | 0–3 | 0.3333 |

### First-Round 2026–27 Matchups

| Slot | Matchup (Home vs Away) | Coaches (Bowl W-L) | \(x\) (Home − Away) | Lens Favors |
|---|---|---|---|---|
| R1A | BYU vs Indiana | Kalani Sitake (6–2) vs Curt Cignetti (3–1) | +0.0429 | **BYU** |
| R1B | Tennessee vs Iowa | Josh Heupel (3–5) vs Kirk Ferentz (11–11) | -0.0714 | **Iowa** |
| R1C | Texas vs Boise State | Steve Sarkisian (5–5) vs Spencer Danielson (0–3) | +0.1667 | **Texas** |
| R1D | Miami vs Texas Tech | Mario Cristobal (6–6) vs Joey McGuire (2–2) | 0.0000 | **Even** |

*(Note: given `verdict: none`, these leans should not be treated as a validated ATS edge; Wake Forest's interim coach Justin Kramer in the Rose Bowl quarterfinal is the main coaching-continuity flag in the bracket.)*

## Caveats

- **5 cancelled 0–0 COVID bowls** in `src/data/history.json` are left blank in `feature.csv`; `harness.py` still includes them in the SU/ATS loop via mean imputation, though 481 of 487 games have non-zero ATS residuals and picks.
- **Lower-division postseason excluded:** Coaches with extensive FCS/D-II/D-III/NAIA playoff histories (e.g., Curt Cignetti at IUP/Elon/JMU, Lance Leipold, Craig Bohl, Chris Klieman) are evaluated strictly on their **FBS** bowl/CFP records.
- **Vacated wins & co-head coaches:** Wikipedia's `{{CFB Yearly Record Entry}}` reflects on-field results (and credits co-head coach appearances such as Kyle Whittingham's 2005 Fiesta Bowl).
- **Reproducibility:** Re-run the full pipeline from cached data with:
  ```bash
  python3 research/coach-pedigree/collect_bowls.py
  python3 research/coach-pedigree/collect_coaches.py
  python3 research/coach-pedigree/build_feature.py
  python3 research/harness.py research/coach-pedigree/feature.csv --out research/coach-pedigree/results.json
  python3 research/coach-pedigree/build_current.py
  ```
