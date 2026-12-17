# Body Clock Lens (`body-clock`)

**Verdict: `none`** — No measurable edge against the Vegas closing line across 487 bowl and playoff games (2014–2025).

## Hypothesis

Teams playing far from their home time zone — especially West Coast teams in early Eastern kickoffs — suffer circadian misalignment (jet lag + playing away from the late-afternoon/early-evening athletic performance peak) and underperform market expectations.

## Data Sources & Reproducibility

All raw data is public, pre-game (zero lookahead), and cached under `research/body-clock/data/`:

- **Game kickoffs & spreads**: `src/data/history.json` (487 bowl/playoff games, 2014–2025 seasons; all games fall in December or January, when US/Bahamas venues observe Standard Time with no DST ambiguity). All 487 kickoff timestamps match the ESPN summary API (`0` discrepancies; kickoffs span 11:00 AM ET to 10:30 PM ET).
- **Game venues**: ESPN Summary API (`https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event=<id>`, `gameInfo.venue`), cached in `data/game_venues.json`. Returned city/state for 486/487 games; the single null-venue record (`401135269`, 2019 SoFi Hawai'i Bowl, Hawai'i vs BYU) was played at Aloha Stadium in Honolulu, HI (`UTC-10`).
- **Campus locations**: ESPN Core Team API (`https://sports.core.api.espn.com/v2/sports/football/leagues/college-football/teams/<id>`, `venue.address`), cached in `data/team_locations.json` (137/137 unique teams resolved). Split-timezone states were verified at the city level (`Moscow, ID = UTC-8`, `Bowling Green, KY = UTC-6`, `Knoxville, TN = UTC-5`, `El Paso, TX = UTC-7`, `Nassau, Bahamas = UTC-5`), saved in `data/team_timezones.json`.
- **2026–27 Bracket**: Team coordinates/time zones, venues, and kickoff times from `src/lib/bracket.ts` (all 12 teams match our resolved timezone table).

To rebuild from cache and re-run the harness:

```bash
python3 research/body-clock/build_feature.py
python3 research/harness.py research/body-clock/feature.csv --out research/body-clock/results.json
```

## Coverage

- **100.0% (487 / 487 games)** in `feature.csv` (201 games with non-zero body-clock differential; 286 games with equal strain or same-timezone opponents).

## Feature Definition (Pre-Registered Primary Specification)

Chosen up front before inspecting historical ATS residuals so both halves of the hypothesis (time zones crossed and body-clock kickoff hour) enter in natural units (hours) with zero tuned parameters:

For each team $i$ in a game with UTC kickoff hour $u$ and venue Standard Time offset $\text{tz}_v$:

$$h_i = (u + \text{tz}_i) \bmod 24 \quad (\text{team body-clock kickoff hour, } \in [6.0, 22.5])$$

$$\text{strain}_i = |\text{tz}_v - \text{tz}_i| + |h_i - 17.0|$$

$$x = \text{strain}_{\text{away}} - \text{strain}_{\text{home}}$$

- $|\text{tz}_v - \text{tz}_i|$ measures time zones crossed (jet lag displacement).
- $|h_i - 17.0|$ measures hours away from the 5:00 PM (17:00) circadian athletic performance peak, penalizing both morning body-clock kickoffs (e.g., 9:00 AM PT in a noon ET game $\rightarrow 8$ hrs) and late-night body-clock kickoffs (e.g., 10:30 PM ET in a West Coast night game $\rightarrow 5.5$ hrs).
- Positive $x$ favors the **home** team (away team faces higher total body-clock strain).

## Harness Results

### Primary Specification (`feature.csv`)

| Metric | Value |
|---|---:|
| Games (`n_games`) | 487 |
| Coverage (`coverage`) | 1.000 |
| Corr with ATS residual (`corr_with_ats_residual`) | -0.0354 |
| Permutation p-value (`perm_p`) | 0.4361 |
| ATS picks (`ats_n`) | 481 |
| ATS accuracy (`ats_acc`) | 0.5198 (p = 0.2059) |
| Top-tercile ATS (`top_tercile_ats_acc`, n = 160) | 0.5563 (p = 0.0894) |
| SU accuracy — model (`su_acc_model`) | 0.6407 |
| SU accuracy — spread only (`su_acc_spread_only`) | 0.6263 |
| SU accuracy — Vegas favorite (`su_acc_vegas_favorite`) | 0.6263 |
| Log loss — model (`logloss_model`) | 0.63819 |
| Log loss — spread only (`logloss_spread_only`) | 0.64005 |
| Log loss gain (`logloss_gain`) | +0.00186 |
| Flips (`flips`) | 21 (win rate 0.6667) |
| **Verdict** | **`none`** |

### Pre-Specified Sensitivity Variants (Not Used as Primary)

All four component decompositions also return **`none`**:

| Variant | Definition (away minus home) | Corr w/ ATS | `perm_p` | `ats_acc` | `logloss_gain` | Verdict |
|---|---|---:|---:|---:|---:|---|
| **Primary** | `strain_away - strain_home` | -0.0354 | 0.4361 | 0.5198 | +0.00186 | `none` |
| `tz_crossed_only` | `\|tz_v - tz_a\| - \|tz_v - tz_h\|` | +0.0135 | 0.7736 | 0.4595 | -0.00127 | `none` |
| `peak_dist_only` | `\|h_a - 17\| - \|h_h - 17\|` | -0.0607 | 0.1812 | 0.5198 | -0.00136 | `none` |
| `eastward_only` | `max(0, tz_v - tz_a) - max(0, tz_v - tz_h)` | +0.0445 | 0.3347 | 0.4927 | -0.00309 | `none` |
| `early_kickoff_only` | `max(0, 13 - h_a) - max(0, 13 - h_h)` | -0.0145 | 0.7451 | 0.5073 | -0.00218 | `none` |

## Honest Interpretation

There is **no reliable body-clock edge against the closing line** in college football bowl and playoff games:

1. **Wrong sign on the primary correlation**: `corr_with_ats_residual` is `-0.0354` ($p = 0.4361$), slightly *opposite* the hypothesized direction. The 51.98% LOSO ATS accuracy and 21 SU flips (66.7%) come from the model fitting a weak negative slope (fading the hypothesized body-clock advantage), which is statistically indistinguishable from noise (`ats_p = 0.2059`, `logloss_gain = +0.00186`).
2. **Extreme West-Coast-at-early-East games almost never occur in bowl season**: Across 487 games over 12 seasons, only **2** team-games had a Pacific or Hawaii team playing in the Eastern time zone at or before 10:30 AM body-clock time (2021 Quick Lane Bowl: Nevada 8:00 AM body clock, missed spread by 22.5; 2025 CFP Quarterfinal Orange Bowl: Oregon 9:00 AM body clock, covered by 24.5).
3. **Long bowl arrival windows dilute jet lag**: Across 135 team-games crossing $\ge 2$ time zones (133 non-pushes), traveling teams went **67–66 ATS (50.4%)** — 14–16 (46.7%) eastward and 53–50 (51.5%) westward. Unlike regular-season games where road teams fly in 24 hours before kickoff, bowl teams typically arrive 4–7 days early, allowing substantial circadian entrainment before kickoff.

## 2026–27 CFP Bracket (`current.json`)

Per the raw primary feature (note: given the `none` verdict, these are descriptive body-clock differentials, not a validated ATS edge):

| Slot | Matchup (Home vs Away) | Venue (TZ) | Kickoff (UTC) | Home BC Hr / TZ Crossed | Away BC Hr / TZ Crossed | `x` (hrs) | Lens Favors |
|---|---|---|---|---|---|---:|---|
| R1A | BYU vs Indiana | Provo, UT (`-7`) | 2026-12-19 01:00Z | 18:00 / 0 TZ (strain 1.0) | 20:00 / 2 TZ (strain 5.0) | +4.0 | **BYU** |
| R1B | Tennessee vs Iowa | Knoxville, TN (`-5`) | 2026-12-19 17:00Z | 12:00 / 0 TZ (strain 5.0) | 11:00 / 1 TZ (strain 7.0) | +2.0 | **Tennessee** |
| R1C | Texas vs Boise State | Austin, TX (`-6`) | 2026-12-19 20:30Z | 14:30 / 0 TZ (strain 2.5) | 13:30 / 1 TZ (strain 4.5) | +2.0 | **Texas** |
| R1D | Miami vs Texas Tech | Miami Gardens, FL (`-5`) | 2026-12-20 00:30Z | 19:30 / 0 TZ (strain 2.5) | 18:30 / 1 TZ (strain 2.5) | 0.0 | **Even** |

Bye teams' quarterfinal baseline strain: Utah (`0.5` hrs, Fiesta Bowl in Glendale, AZ, 0 TZ, 17:30 BC), Georgia (`1.0` hrs, Peach Bowl in Atlanta, GA, 0 TZ, 16:00 BC), Notre Dame (`6.0` hrs, Cotton Bowl in Arlington, TX, 1 TZ, 12:00 BC), Wake Forest (`6.0` hrs, Rose Bowl in Pasadena, CA, 3 TZ, 20:00 BC).

## Caveats

- **Arrival-date heterogeneity**: Actual team arrival dates at bowl sites are not available in public game feeds. Campus-hosted CFP first-round games (introduced in 2024) involve shorter travel windows (~1–2 days, closer to regular-season road trips) than traditional bowls (4–7 days); the 2014–2025 dataset is overwhelmingly traditional bowls, so a campus-only CFP first-round effect cannot yet be isolated with statistical power.
- **No-lookahead note**: Campus locations are taken from current ESPN team venue metadata (static across 2014–2025 for all 137 schools' time zones). One historical venue (`401135269`, 2019 Hawai'i Bowl) was missing from ESPN's summary payload and filled from the bowl's known site (Aloha Stadium, Honolulu, HI).
- **Market efficiency**: Any genuine travel/kickoff penalty that exists in college football is publicly known weeks in advance when bowl matchups and kickoff times are announced, giving oddsmakers ample time to price it into the closing spread.
