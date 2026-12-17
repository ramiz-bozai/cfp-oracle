# Altitude (`elevation`) Lens Research

**Verdict:** `none` — No measurable predictive signal beyond the Vegas closing spread on the 2014–2025 bowl and playoff dataset (`r = +0.0286`, `perm_p = 0.5264`, `ats_acc = 50.52%`, `logloss_gain = -0.00239`).

---

## 1. Hypothesis

Teams acclimatized to low elevation underperform when playing at high-altitude venues due to reduced barometric pressure (hypoxia) and altered ball aerodynamics, while teams accustomed to altitude are unaffected when playing at or below their home elevation.

## 2. Pre-Registered Feature Definition

For each game with venue elevation \(V\) (feet) and home/away campus elevations \(C_{\text{home}}, C_{\text{away}}\) (feet):

$$\text{shock}(\text{team}) = \max(0, V - C_{\text{team}})$$

$$x = \text{shock}(\text{away}) - \text{shock}(\text{home}) = \max(0, V - C_{\text{away}}) - \max(0, V - C_{\text{home}})$$

- **Sign convention:** Positive \(x\) means the away team faces a larger upward altitude climb than the home team, favoring the **HOME** team.
- **Justification:** Acute hypoxic stress only occurs when ascending above a team's home elevation (\(V > C\)). Descending to sea level does not cause hypoxia. Unlike \(V - C\) (where \(V\) cancels out completely to \(C_{\text{home}} - C_{\text{away}}\)) or \(|V - C|\) (which penalizes high-altitude teams playing at sea level and conflates home-field advantage in campus games), \(\max(0, V - C)\) specifically isolates differential upward elevation shock.

## 3. Data Sources & Coverage

- **Game venues (487 games):** ESPN College Football Summary API (`https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event=<id>`, `gameInfo.venue`), cached in `data/game_venues.json`.
  - **1-game fallback:** ESPN returns `venue: null` for event `401135269` (2019 SoFi Hawai'i Bowl, Hawai'i vs BYU), which was played at Aloha Stadium in Honolulu, HI.
- **Team home venues (137 unique teams):** ESPN Core Teams API (`https://sports.core.api.espn.com/v2/sports/football/leagues/college-football/teams/<id>`, `venue.address`), cached in `data/team_venues.json`.
- **Elevations (149 unique city/state/country locations):** Open-Meteo Geocoding API (`https://geocoding-api.open-meteo.com/v1/search`, which returns coordinates and DEM elevation in meters, converted to feet via \(\times 3.280839895\)), cached in `data/locations.json`.
  - **1-location fallback:** Open-Meteo Geocoding omits elevation for New Orleans, LA (below/at sea level); filled via USGS 3DEP Elevation Point Query Service (`epqs.nationalmap.gov`, `-0.1 ft`).
- **Coverage:** **487 / 487 games (100.0%)**, 0 missing values.
- **Lookahead:** None. Geographic elevations are static physical constants known prior to kickoff.
- **Reproducibility:** Run `python3 research/elevation/collect.py` (uses cached JSON in `data/` if present), then `python3 research/elevation/build.py`, then `python3 research/harness.py research/elevation/feature.csv --out research/elevation/results.json`.

## 4. Backtest Results (`results.json`)

Unmodified output of `python3 research/harness.py research/elevation/feature.csv --out research/elevation/results.json`:

| Metric | Value |
|---|---|
| `n_games` | 487 |
| `coverage` | 1.000 (487 / 487) |
| `corr_with_ats_residual` | +0.0286 |
| `perm_p` | 0.5264 |
| `ats_n` | 481 |
| `ats_acc` | 0.5052 (50.52%, break-even 52.38%) |
| `ats_p` | 0.4277 |
| `top_tercile_n` | 160 |
| `top_tercile_ats_acc` | 0.5312 (53.12%) |
| `top_tercile_p` | 0.2384 |
| `su_acc_model` | 0.6242 |
| `su_acc_spread_only` | 0.6263 |
| `su_acc_vegas_favorite` | 0.6263 |
| `logloss_model` | 0.64244 |
| `logloss_spread_only` | 0.64005 |
| `logloss_gain` | -0.00239 |
| `flips` | 1 |
| `flip_win_rate` | 0.0000 |
| `verdict` | **`none`** |

## 5. Sensitivity Variants (Not Primary)

To verify the null result is not an artifact of functional form, four alternative specifications were evaluated with the same harness (the pre-registered primary specification remains the sole basis for `feature.csv` and `results.json`):

| Specification | Coverage | `corr` | `perm_p` | `ats_acc` | `top_tercile_ats_acc` | `logloss_gain` | Verdict |
|---|---:|---:|---:|---:|---:|---:|---|
| **Primary:** \(\max(0, V - C_a) - \max(0, V - C_h)\) | 1.000 | +0.0286 | 0.5264 | 0.5052 | 0.5312 | -0.00239 | `none` |
| Symmetric abs: \(\|V - C_a\| - \|V - C_h\|\) | 1.000 | +0.0644 | 0.1587 | 0.5343 | 0.5062 | -0.00198 | `none` |
| Signed campus diff: \(C_h - C_a\) | 1.000 | -0.0309 | 0.4979 | 0.4761 | 0.4750 | -0.00124 | `none` |
| High-alt only (\(V \ge 2000\text{ ft}\), else 0) | 1.000 | +0.0288 | 0.5234 | 0.5052 | 0.4875 | -0.00217 | `none` |
| High-alt subset (\(V \ge 2000\text{ ft}\), blank else; \(n=55\)) | 0.113 | +0.0913 | 0.5094 | 0.4927 | 0.4875 | -0.00288 | `insufficient-data` |

Every full-coverage variant yields `verdict = "none"` and negative log-loss gain. Even the symmetric absolute variant (`|V - Ca| - |V - Ch|`) fails permutation testing (`p = 0.1587`), drops to 50.62% in its top tercile, and worsens log-loss (`-0.00198`).

## 6. Honest Interpretation

Differential campus-to-venue altitude shock does **not** beat the Vegas closing spread in bowl and playoff games:

1. **Sparse high-altitude exposure in bowl history:** Only 55 of 487 games (11.3%) were played at venues \(\ge 2{,}000\text{ ft}\) (Albuquerque 11, El Paso 11, Boise 12, Tucson 10, Las Vegas 11), and only 11 games (2.3%, all New Mexico Bowl at ~4,957 ft) were above 4,000 ft where acute hypoxia is physiologically prominent.
2. **Market efficiency & bowl acclimatization:** Venue and campus elevations are completely public weeks before kickoff, and bowl teams typically arrive 4–7 days early. Any true altitude effect is already priced into the closing line.

This lens should **not** be given meaningful weight against the spread in The Oracle.

## 7. 2026–27 CFP Bracket Take (`current.json`)

Using the same Open-Meteo city elevations and primary specification \(x = \max(0, V - C_{\text{away}}) - \max(0, V - C_{\text{home}})\):

| Slot | Matchup (Home vs Away) | Venue (Elev) | Home Campus | Away Campus | \(x\) (ft) | Lens Favors |
|---|---|---|---:|---:|---:|---|
| R1A | BYU vs Indiana | Provo, UT (4,551 ft) | 4,551 ft | 771 ft | **+3,779.5** | **BYU** (major climb for IU) |
| R1B | Tennessee vs Iowa | Knoxville, TN (906 ft) | 906 ft | 669 ft | +236.2 | Tennessee (negligible) |
| R1C | Texas vs Boise State | Austin, TX (489 ft) | 489 ft | 2,700 ft | 0.0 | Even (low-altitude venue) |
| R1D | Miami vs Texas Tech | Miami Gardens, FL (7 ft) | 7 ft | 3,202 ft | 0.0 | Even (sea-level venue) |

Only **BYU–Indiana** (Provo at 4,551 ft, a +3,780 ft upward climb for Indiana) represents a genuine altitude event—and because the first round is a campus game with a shorter travel window than a traditional bowl, it is the one matchup where altitude is most salient, though historical bowl data provides no evidence of an unpriced ATS edge.

## 8. Caveats

- **City-centroid vs. exact stadium elevation:** Open-Meteo Geocoding resolves city centers rather than exact stadium coordinates. For nearly all schools the difference is under 50 ft; the largest exception among bracket teams is Utah (Salt Lake City center 4,262 ft vs. Rice-Eccles Stadium on the east bench at 4,650 ft, ~388 ft).
- **Bowl vs. on-campus playoff travel:** 464 of 487 historical games are neutral-site bowls with multi-day early arrivals, whereas CFP first-round games (only 4 games in 2024–2025) are on-campus with typical road-game travel windows. Historical bowl data may understate acute altitude shock in on-campus December playoff games like Indiana at BYU, though there is no historical sample large enough to test that sub-hypothesis yet.
- **No indoor/pressurized adjustment:** Stadiums are not pressurized, so indoor venues (e.g., Allegiant Stadium in Las Vegas at 2,001 ft) still share ambient barometric pressure.
