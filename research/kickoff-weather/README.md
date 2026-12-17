# Kickoff Weather (`kickoff-weather`)

## Hypothesis

Warm-climate teams underperform in cold or windy outdoor bowl/playoff games, while indoor domes and warm outdoor games neutralize any cold-weather team advantage.

## Data Sources & Reproducibility

All raw data is cached in `research/kickoff-weather/data/` and built by the scripts in this folder:

1. **Game venues & indoor status (`collect_venues.py`)**:
   - ESPN Summary API (`site.api.espn.com/.../summary?event=<id>`) for all 487 games in `src/data/history.json`.
   - ESPN Core Venue API (`sports.core.api.espn.com/.../venues/<id>`) for authoritative `indoor` (dome/retractable roof) flags across all 62 unique bowl venues (14 indoor, 48 outdoor).
   - ESPN Core Team API (`sports.core.api.espn.com/.../teams/<id>`) for all 137 unique teams' home campus cities.
   - **Single manual venue fill-in**: ESPN returned an empty venue object for game `401135269` (2019 SoFi Hawai'i Bowl, Hawai'i vs BYU), which was played at Aloha Stadium (ESPN venue `3610`, Honolulu, HI, outdoor).
2. **Geocoding (`geocode.py`)**:
   - Open-Meteo Geocoding API (`geocoding-api.open-meteo.com`) for all 149 unique venue and team cities (141 exact API matches + 8 standard campus/stadium coordinates such as University Park, PA; Notre Dame, IN; West Point, NY; Nassau, Bahamas).
3. **Historical kickoff weather & team December climatology (`collect_weather.py`)**:
   - **NASA POWER API (MERRA-2 reanalysis, free, no API key)**:
     - **Team December climate normals**: Daily `T2M` (2m air temperature) over **December 2004–2013** (310 December days per team), strictly prior to the 2014–2025 evaluation sample (**zero lookahead**).
     - **Kickoff weather**: Hourly UTC `T2M`, `RH2M`, `WS10M`, and `PRECTOTCORR` linearly interpolated to the exact kickoff timestamp for all 359 outdoor games. Apparent ("feels-like") temperature is computed using the standard Steadman (1994) / BoM formula (the same apparent-temperature model used by Open-Meteo). Indoor/dome games (128 games) are set to controlled 72°F / 0 mph wind.
   - *Note on API choice*: Open-Meteo's Archive API hit its hourly weighted-request quota during multi-year climatology collection, so we collected both climatology and hourly kickoff weather uniformly from NASA POWER MERRA-2 for 100% dataset homogeneity. Across the 131 teams fetched from Open-Meteo ERA5 before rate-limiting, December mean temperatures correlated at **r = 0.9908** (MAD = 2.0°F) with NASA POWER.
4. **Current 2026–27 bracket (`build_current.py`)**:
   - Team December normals from the same 2004–2013 NASA POWER baseline; first-round kickoff weather forecasts (`feelsF`, `tempF`, `windMph`) from `src/data/seed.json`.

## Coverage

- **487 / 487 games (100.0%)** in `src/data/history.json` (128 indoor/dome games, 359 outdoor games).
- **140 games** have a non-zero weather mismatch (`x != 0`); **347 games** are neutralized (`x = 0`, comprising 128 dome games and 219 warm outdoor games where kickoff apparent temperature was at or above both teams' December normals).

## Exact Feature Definition (Pre-Registered Primary)

For each team \(i \in \{\text{home}, \text{away}\}\), let \(T^{\text{dec}}_i\) be its 2004–2013 home December mean temperature (°F), and let \(T^{\text{eff}}_{\text{game}}\) be the kickoff Steadman apparent temperature (°F, incorporating air temperature, wind speed, and humidity).

Define each team's kickoff cold/wind shock:

\[
\text{shock}_i = \begin{cases}
0 & \text{if venue is indoor (dome)} \\
\max\bigl(0,\; T^{\text{dec}}_i - T^{\text{eff}}_{\text{game}}\bigr) & \text{if venue is outdoor}
\end{cases}
\]

The game feature is:

\[
x = \text{shock}_{\text{away}} - \text{shock}_{\text{home}}
\]

- **Sign**: Positive \(x\) favors the **HOME** team (the away team faces a larger cold/wind shock relative to its home climate than the home team does).
- **Zero free parameters**: No tuned thresholds or weights; directly encodes both halves of the hypothesis (warm-climate teams suffer cold/wind shock outdoors; domes and warm games neutralize the effect to 0).

## Backtest Results (`research/harness.py`)

Run unmodified via `python3 research/harness.py research/kickoff-weather/feature.csv --out research/kickoff-weather/results.json`:

| Metric | Value |
|---|---|
| Verdict | **`weak`** |
| Games (`n_games`) | 487 |
| Coverage (`coverage`) | 1.000 |
| Correlation with ATS residual (`corr_with_ats_residual`) | +0.0892 |
| Permutation p-value (`perm_p`) | 0.0550 |
| ATS picks (`ats_n`) | 481 |
| ATS accuracy (`ats_acc`) | 0.5218 (p = 0.1809) |
| Top-tercile ATS (`top_tercile_ats_acc`, n = 160) | **0.5875 (p = 0.0162)** |
| SU accuracy — model (`su_acc_model`) | **0.6509** |
| SU accuracy — spread only (`su_acc_spread_only`) | 0.6263 |
| SU accuracy — Vegas favorite (`su_acc_vegas_favorite`) | 0.6263 |
| Log loss — model (`logloss_model`) | 0.63310 |
| Log loss — spread only (`logloss_spread_only`) | 0.64005 |
| Log-loss gain (`logloss_gain`) | **+0.00695** |
| Flips off spread-only favorite (`flips`) | 26 |
| Flip win rate (`flip_win_rate`) | **0.7308** (19/26) |

### Secondary Diagnostic Variants (Not Used as Primary)

Per research protocol, we kept our pre-registered primary specification above rather than selecting the best-looking variant. All four pre-specified diagnostics are reported here for transparency:

| Variant | Coverage | `r` (ATS resid) | `perm_p` | `ats_acc` | `top_tercile_ats_acc` | `logloss_gain` | Verdict |
|---|---|---|---|---|---|---|---|
| **Primary: Asymmetric Cold/Wind Shock** | **1.000** | **+0.0892** | **0.0550** | **0.5218** | **0.5875** | **+0.00695** | **`weak`** |
| A: Coldness × Climate Diff `(Ta - Th) * max(0, 65 - T_app)/25` | 1.000 | +0.0946 | 0.0405 | 0.5405 | 0.5938 | +0.00623 | `edge` |
| B: Symmetric Thermal Mismatch `\|Ta - T_eff\| - \|Th - T_eff\|` | 1.000 | +0.0860 | 0.0555 | 0.4990 | 0.5125 | -0.00045 | `weak` |
| C: Raw Air Temp Cold Shock (no wind chill) | 1.000 | +0.0932 | 0.0432 | 0.5073 | 0.5500 | +0.00660 | `weak` |
| D: Outdoor-only primary (domes left missing) | 0.737 | +0.1002 | 0.0602 | 0.5052 | 0.5687 | +0.00668 | `weak` |

## Honest Interpretation

1. **There is real, directionally consistent signal — concentrated in the subset of games that actually have cold/wind mismatches.** The pre-registered primary specification earns a **`weak`** verdict (just shy of `edge` at `perm_p = 0.0550` and full-sample `ats_acc = 0.5218`), largely because 347 of 487 bowl games are indoors or warm (`x = 0`), and the harness evaluates ATS across all 481 non-push games (assigning a tiny constant sign to zero-feature games via mean-centering).
2. **Where the weather mismatch is actually present, the effect is much sharper**:
   - Top-tercile ATS (the 160 games with largest predicted weather edge): **58.75% (94/160, p = 0.0162)**.
   - Raw sign of `x` on the 138 non-push games with `x != 0`: **58.0% (80/138)**.
   - Strong mismatches (`|x| >= 10°F`, n = 38): **63.2% (24/38)**.
   - **Neutral-site bowls (`neutral == True`, n = 121)**: **59.5% (72/121)** — confirming the effect is NOT merely home-field advantage in campus playoff games.
   - **Straight-up probability calibration**: adding `x` to the closing spread improves out-of-sample log loss by **+0.00695**, raises SU accuracy from **62.63% to 65.09%**, and wins **19 of 26 (73.1%)** games where it flips the spread-only favorite.
3. **Domes truly neutralize rather than invert**: Variant B (which gives warm-climate teams an advantage in 72°F domes) collapses to `logloss_gain = -0.00045` and `top_tercile_ats_acc = 0.5125`, supporting the hypothesis that domes neutralize cold-weather teams rather than hurting them.

## 2026–27 CFP Bracket (`current.json`)

Using the 2004–2013 NASA POWER December normals and the kickoff forecasts in `src/data/seed.json`:

| Slot | Matchup (Home vs Away) | Venue & Forecast | Home Dec Norm / Shock | Away Dec Norm / Shock | `x` | Lens Favors | Vegas |
|---|---|---|---|---|---|---|---|
| R1A | BYU vs Indiana | Provo, UT · 38.6°F (feels 31.8°F, 3 mph) | 24.4°F / 0.0°F | 32.2°F / 0.4°F | **+0.44** | **BYU** (tiny) | IU -1.5 |
| R1B | Tennessee vs Iowa | Knoxville, TN · 43.3°F (feels 37.6°F, 3 mph) | 39.3°F / 1.7°F | 25.2°F / 0.0°F | **-1.66** | **Iowa** (slight) | TENN -4.5 |
| R1C | Texas vs Boise State | Austin, TX · 62.5°F (feels 55.7°F, 4 mph) | 49.9°F / 0.0°F | 28.7°F / 0.0°F | **0.00** | **Neutral** | TEX -18.5 |
| R1D | Miami vs Texas Tech | Miami Gardens, FL · 64.3°F (feels 56.4°F, 16 mph) | 72.6°F / 16.2°F | 39.8°F / 0.0°F | **-16.19** | **Texas Tech** (strong) | MIA -8.5 |

- **Later rounds**: Peach, Cotton, Fiesta, Sugar, and the National Championship are all indoors (domes -> `x = 0.0`, completely neutralized). Only the outdoor Rose Bowl (Pasadena) and Orange Bowl (Miami Gardens) remain weather-active.

## Caveats

- **Sparse active set**: 71% of historical bowl games (347/487) are domes or warm outdoor games with `x = 0`, so this lens should be treated as a **conditional tiebreaker / active-only signal** rather than an every-game predictor.
- **Reanalysis grid resolution**: NASA POWER MERRA-2 is a ~0.5° × 0.625° meteorological reanalysis grid, not on-field stadium thermometers; local microclimates (stadium wind shelter, coastal sea breezes) add measurement noise.
- **Open-air canopy**: SoFi Stadium (Inglewood, CA) is tagged `indoor=False` by ESPN because it is open-sided (ambient temperature), though its canopy shields the field from wind and rain.
- **Miami-Texas Tech (R1D) nuance**: Miami's `-16.19°F` shock occurs at its *own* home stadium in 64.3°F air with 16.2 mph wind (feels-like 56.4°F). While genuinely cool and breezy relative to Coral Gables' 72.6°F December normal, 64°F air is far milder than a freezing Midwest/Mountain kickoff, so the true physical penalty may be smaller than in a sub-freezing game.
- **Forecast uncertainty**: 2026–27 Round 1 values use pre-game forecasts from `src/data/seed.json` (which are no-lookahead), whereas historical backtest values use realized reanalysis kickoff weather (actual weather is known only at kickoff, though 24–48h forecasts are very close to realized temperatures).
