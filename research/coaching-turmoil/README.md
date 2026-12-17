# Coaching Turmoil (`coaching-turmoil`)

## Hypothesis

Teams whose head coach was fired, resigned, retired, or left for another job before a bowl or playoff game—especially those led by an interim or newly hired December head coach—underperform the closing Vegas spread due to staff disruption, game-plan discontinuity, and (in the modern era) transfer-portal departures. External poaching of an offensive or defensive coordinator to an FBS head coaching job before the bowl creates a smaller but directionally similar penalty.

## Data Sources & Reproducibility

All data was collected from public Wikipedia sources via the MediaWiki API and cached under `research/coaching-turmoil/data/`:

1. **FBS Coaching Changes (2014–2026):** `data/wiki_seasons/{year}_coaching_changes.wikitext`, parsed by `parse_wiki.py` into `data/wiki_coaching_changes.json` (475 total coaching-change rows across 2014–2026, 0 missing dates). Each season's `<YEAR> NCAA Division I FBS football season#Coaching changes` table records school, outgoing coach, exact announcement date, reason, replacement, and (for 2021–2026) the replacement's previous position.
2. **2014–2020 Newly Hired HC Previous Positions:** `data/coach_infoboxes_2014_2020.json` (142/142 coach infoboxes fetched by `fetch_details.py`), extracting `coach_yearsN`/`coach_teamN` to identify offensive and defensive coordinators poached as external FBS head coaches uniformly across all 12 historical seasons (2014–2025).
3. **Team-Season Infoboxes:** `data/team_season_infoboxes.json` (103/103 team-season infoboxes fetched by `fetch_details.py` for bowl teams with a pre-bowl HC change) to distinguish cases where an interim or newly hired HC coached the bowl (`head_coach2` present or interim named) from lame-duck HCs who announced a departure/retirement but stayed to coach the bowl.

**No-lookahead guarantee:** Every event is filtered strictly by `event_date < game_date` (UTC kickoff date from `src/data/history.json`). Post-bowl coaching changes (34 team-games in 2014–2025) and same-day announcements are excluded.

## Coverage

- **487 / 487 games (100.0% coverage)** across 2014–2025. Absence of a team from the comprehensive FBS coaching-changes registry is an observed `0.0`, not missing data.
- **146 / 487 games (30.0%)** have a non-zero turmoil differential (`x != 0`).
- Team-game event counts (out of 974 team-games): `HC_ABSENT`: 86, `HC_LAME_DUCK`: 11, `HC_PROMOTED_INTERIM`: 7, `COORD_POACHED`: 77.

## Exact Feature Definition (Pre-registered Primary Specification)

For each team entering a bowl or playoff game on UTC date `gdate`, using only events with `date < gdate`:

- **`+2.0` (`HC_ABSENT`):** Regular-season head coach departed, was fired, or was replaced before the bowl and an interim HC or newly hired December HC coaches the bowl game.
- **`+1.0` (`HC_LAME_DUCK` or `HC_PROMOTED_INTERIM`):** Head coach announced departure/retirement/hiring elsewhere before the bowl but stayed to coach the bowl (lame duck), *or* an in-season interim (after a Sep–Nov 15 firing/resignation) was already promoted to permanent HC before the bowl.
- **`+1.0` per coordinator (`COORD_POACHED`):** An offensive or defensive coordinator (`OC`, `DC`, `co-OC`, `co-DC`) was hired as an external FBS head coach strictly before `gdate`.
- Preseason permanent transitions (May–August, non-interim, e.g., 2017 Oklahoma) are excluded (`0.0`).

The signed game-level feature in `feature.csv` is:

$$x = T(\text{away}) - T(\text{home})$$

so **positive `x` favors the HOME team** (away team has greater coaching turmoil).

## Harness Results (`results.json`)

Executed unmodified via:
`python3 research/harness.py research/coaching-turmoil/feature.csv --out research/coaching-turmoil/results.json`

| Metric | Primary (`feature.csv`) | Ablation 1: HC-only | Ablation 2: Binary `HC_ABSENT` |
|---|---:|---:|---:|
| Verdict | **`edge`** | `weak` | `weak` |
| Coverage | **1.000** (487/487) | 1.000 | 1.000 |
| Corr. with ATS residual | **+0.0926** | +0.0900 | +0.0893 |
| Permutation `p` (two-sided) | **0.0480** | 0.0540 | 0.0542 |
| LOSO ATS accuracy (`n`) | **53.64%** (481) | 54.00% (450) | 52.81% (481) |
| LOSO ATS binomial `p` | **0.0605** | 0.0494 | 0.1179 |
| Top-tercile ATS accuracy (`n`) | **57.50%** (160) | 54.67% (150) | 55.00% (160) |
| Top-tercile `p` | **0.0343** | 0.1442 | 0.1178 |
| SU accuracy (model vs spread) | **63.24%** vs 62.63% | 63.24% vs 62.63% | 63.24% vs 62.63% |
| Log-loss gain over spread | **+0.00135** | +0.00205 | +0.00209 |
| Vegas-favorite flips (win rate) | **11 (63.64%)** | 7 (71.43%) | 7 (71.43%) |

All three specifications agree in direction and magnitude; the primary pre-registered specification was not tuned on backtest outcomes.

## Honest Interpretation

- **Real, modest edge:** On the 145 non-push games where `x != 0`, backing the more stable coaching staff went **80–65–1 ATS (55.2%)** with a **+2.84-point** mean ATS margin. Top-tercile LOSO picks (which isolate the games with actual turmoil differentials) hit **57.50% ATS (`p = 0.0343`)**.
- **Strong era shift (transfer portal / NIL effect):**
  - **2014–2019 (pre-portal):** 31–32–1 ATS (49.2%, +0.66 pts mean ATS margin) — essentially no edge; Vegas priced coaching changes adequately.
  - **2020–2025 (portal/NIL era):** **49–33–0 ATS (59.8%, +4.54 pts mean ATS margin)**. When a head coach leaves in December today, the immediate 30-day transfer-portal window compounds coaching disruption with roster attrition and opt-outs, and closing lines appear to under-adjust.
- **Component breakdown (isolated single-component vs `0.0` opponent):**
  - `HC_ABSENT` alone: 35–28–1 ATS (55.6%, **+4.22 pts**) — the strongest driver.
  - `HC_LAME_DUCK` alone: 4–3–0 (57.1%, +0.71 pts, small sample).
  - `HC_PROMOTED_INTERIM` alone: 4–2–0 (66.7%, -1.42 pts, small sample).
  - `COORD_POACHED` alone: 28–27–0 (50.9%, **+2.36 pts**) — noisier on its own, but widens coverage and strengthens the combined top-tercile ATS signal.

## 2026–27 CFP Bracket (`current.json`)

As of December 17, 2026, three of the 12 CFP teams have verified pre-game coaching turmoil:

| Seed | Team | Turmoil Score | Pre-Game Event |
|---:|---|---:|---|
| 4 | **Wake Forest** | **2.0** | HC Jake Dickert hired by Michigan (Dec 11, 2026); Justin Kramer named interim HC for CFP |
| 1 | **Georgia** | **1.0** | DC Glenn Schumann hired as HC by Florida State (Nov 23, 2026) |
| 7 | **Miami** | **1.0** | OC Shannon Dawson hired as HC by Florida Atlantic (Dec 10, 2026) |
| — | All other 9 CFP teams | **0.0** | Intact HC, OC, and DC |

**First-Round Matchups (`x = turmoil(away) - turmoil(home)`):**
- **R1A — BYU vs Indiana:** `0.0` vs `0.0` (`x = 0.0`, **even**)
- **R1B — Tennessee vs Iowa:** `0.0` vs `0.0` (`x = 0.0`, **even**)
- **R1C — Texas vs Boise State:** `0.0` vs `0.0` (`x = 0.0`, **even**)
- **R1D — Miami vs Texas Tech:** `1.0` vs `0.0` (`x = -1.0`, **favors Texas Tech**)

**Quarterfinal lookahead:** The lens leans against **No. 4 Wake Forest** in the Rose Bowl (`x = -2.0` vs the Texas/Boise State winner) and mildly against **No. 1 Georgia** in the Peach Bowl (`x = -1.0` vs the BYU/Indiana winner).

## Caveats

1. **Sparse signal in playoff games:** Only 10 of 487 historical games were CFP games with `x != 0` (6–4 ATS, +2.80 pts). Most of the statistical power comes from non-CFP bowls (74–61–1, 54.8%), where opt-outs and motivation interact heavily with coaching departures.
2. **Lateral coordinator moves and firings omitted:** To guarantee uniform, zero-lookahead coverage across all 12 seasons (2014–2025) and 2026, `COORD_POACHED` tracks only coordinators hired as external FBS head coaches. Coordinators who were fired, took NFL jobs, or moved laterally to another coordinator job before a bowl are not systematically captured.
3. **Borderline full-sample significance:** While the primary specification meets all `edge` thresholds (`perm_p = 0.048`, `ats_acc = 53.64%`, `ats_p = 0.0605`, `top_tercile_ats_acc = 57.50%`), the HC-only ablations sit just above `perm_p = 0.05` (`0.054`), and the effect is heavily concentrated in 2020–2025.
4. **Non-coordinator staff departures:** Position-coach departures (e.g., Georgia AHC/DBs coach Donte Williams hired by Eastern Michigan on Nov 25, 2026) are excluded under the pre-registered OC/DC rule.
