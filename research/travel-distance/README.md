# Travel Distance (`travel-distance`)

## Hypothesis

Teams that travel farther from campus to a bowl or playoff venue underperform the closing spread due to travel fatigue, unfamiliar routine, and reduced fan presence.

## Feature Definition (Pre-Registered Primary Specification)

For each game,

$$x = d(\text{away campus},\ \text{game venue}) - d(\text{home campus},\ \text{game venue})$$

where $d(a, b)$ is the great-circle distance in statute miles computed via the Haversine formula with mean Earth radius $R = 3958.7613$ miles.

- **Sign convention:** Positive $x$ means the away team travels farther than the home team, favoring the **home** team.
- **Campus-site games (`neutral = false`):** Handled identically with no special-case adjustment—when the home team hosts on campus, $d(\text{home}, \text{venue}) \approx 0$ and $x \approx d(\text{away}, \text{venue}) > 0$.
- **No lookahead:** Team campus locations and bowl venue cities are fixed geographic facts known prior to kickoff.
- **Single specification:** No search over alternative transforms (logs, thresholds, time-zone splits) was performed to optimize the backtest.

## Data Sources & Coverage

- **Game venues (487 games):** ESPN Summary API (`https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event=<id>`, `gameInfo.venue`), cached in `data/espn_game_venues.json`.
  - One game (`401135269`, 2019 SoFi Hawai'i Bowl, Hawai'i vs BYU) returned an empty `venue` object in ESPN's API and was filled as `Honolulu, HI, USA` (Aloha Stadium, matching the 2014–2018 Hawai'i Bowls).
- **Team campus locations (137 unique teams):** ESPN Core Teams API (`https://sports.core.api.espn.com/v2/sports/football/leagues/college-football/teams/<id>`, `venue.address`), cached in `data/espn_team_venues.json`.
- **Coordinates (149 unique cities):** Open-Meteo Geocoding API (exact city/state/country match) with OpenStreetMap Nominatim fallback for 3 locations (`Bronx, NY`, `USAF Academy, CO`, `Washington, DC`), cached in `data/geocodes.json`.
- **2026–27 CFP bracket:** Team and venue coordinates directly from `src/lib/bracket.ts`.
- **Coverage:** **487 / 487 games (100.0%)**.
  - Home travel distance: mean 689.3 mi, median 572.9 mi, max 4,430.4 mi.
  - Away travel distance: mean 798.3 mi, median 608.7 mi, max 4,792.3 mi.
  - Feature $x$ (`away - home`): mean +109.0 mi, min −4,032.2 mi, max +4,358.1 mi.

To reproduce from cached data (offline):

```bash
python3 research/travel-distance/build_feature.py
python3 research/harness.py research/travel-distance/feature.csv --out research/travel-distance/results.json
```

To re-fetch raw API data and geocodes:

```bash
python3 research/travel-distance/fetch_data.py
python3 research/travel-distance/geocode.py
```

## Backtest Results (`results.json`)

Standard leave-one-season-out backtest via unmodified `research/harness.py` across all 487 bowl and playoff games (2014–2025):

| Metric | Value |
|---|---|
| `verdict` | **`none`** |
| `n_games` | 487 |
| `coverage` | 1.000 (487 / 487) |
| `corr_with_ats_residual` | +0.0299 |
| `perm_p` (2-sided, 4,000 perms) | 0.5134 |
| `ats_n` (non-push picks) | 481 |
| `ats_acc` | 0.4844 (233 / 481) |
| `ats_p` (1-sided binomial) | 0.7671 |
| `top_tercile_n` | 160 |
| `top_tercile_ats_acc` | 0.4375 (70 / 160) |
| `top_tercile_p` | 0.9517 |
| `su_acc_model` | 0.6263 |
| `su_acc_spread_only` | 0.6263 |
| `su_acc_vegas_favorite` | 0.6263 |
| `logloss_model` | 0.64261 |
| `logloss_spread_only` | 0.64005 |
| `logloss_gain` | −0.00256 |
| `flips` | 10 |
| `flip_win_rate` | 0.5000 (5 / 10) |

## Interpretation

**Verdict: `none`.** Travel distance does not provide a measurable edge against the Vegas closing line in bowl and playoff games.

- **No ATS signal:** The univariate correlation between travel-distance differential and the ATS residual is +0.0299 (permutation $p = 0.5134$). Leave-one-season-out ATS accuracy is 48.44% (below both 50% and the 52.38% break-even), and the top tercile of largest travel asymmetries performs *worse* at 43.75% (70/160).
- **Worse probability calibration:** Adding travel distance to the closing-spread logistic model degrades out-of-sample log loss by 0.00256 (`0.64261` vs `0.64005`) and leaves straight-up accuracy unchanged (62.63%, with 5/10 flips winning).
- **Why there is no edge:** Diagnostic checks show that raw scoreboard margin does correlate slightly with proximity ($r(x, \text{margin}) = +0.0738$), but the Vegas closing line already correlates *more* strongly with travel differential ($r(x, -\text{spreadClose}) = +0.1176$). Once the closing line is accounted for, virtually nothing remains ($r = +0.0102$ on the 464 neutral-site games alone; $r = -0.0603$ on the 23 campus/non-neutral games; 39/84 = 46.4% ATS on games with $|x| \ge 1{,}000$ miles). In addition, bowl teams typically arrive at the host city 4–7 days before kickoff, dissipating acute flight fatigue and time-zone jet lag.

## 2026–27 CFP Bracket (`current.json`)

All four first-round CFP games are played on the higher seed's campus, so the raw travel-distance feature favors every campus host. Because the historical verdict is `none`, these figures are descriptive only and should not be used to shade against the market line.

### First-Round Matchups

| Slot | Matchup (Home vs Away) | Venue | Home Miles | Away Miles | $x$ (`away − home`) | Raw Lens Favors |
|---|---|---|---:|---:|---:|---|
| `R1A` | BYU vs Indiana | LaVell Edwards Stadium (Provo, UT) | 0.0 | 1,333.1 | +1,333.1 | BYU |
| `R1B` | Tennessee vs Iowa | Neyland Stadium (Knoxville, TN) | 0.0 | 568.7 | +568.7 | Tennessee |
| `R1C` | Texas vs Boise State | DKR–Texas Memorial Stadium (Austin, TX) | 0.0 | 1,367.6 | +1,367.6 | Texas |
| `R1D` | Miami vs Texas Tech | Hard Rock Stadium (Miami Gardens, FL) | 16.6 | 1,397.0 | +1,380.4 | Miami |

### Bye Teams (Quarterfinal Opening Travel)

| Seed | Team | Opening Slot & Venue | Opening Travel Miles |
|---:|---|---|---:|
| 1 | Georgia | Peach Bowl — Mercedes-Benz Stadium (Atlanta, GA) | 60.5 |
| 2 | Utah | Fiesta Bowl — State Farm Stadium (Glendale, AZ) | 500.2 |
| 3 | Notre Dame | Cotton Bowl — AT&T Stadium (Arlington, TX) | 858.5 |
| 4 | Wake Forest | Rose Bowl — Rose Bowl (Pasadena, CA) | 2,131.5 |

## Caveats

- **City-level geocoding:** Historical coordinates use ESPN's venue/home-venue city rather than exact stadium street coordinates, introducing a few miles of rounding error (e.g., Miami's Coral Gables campus vs Hard Rock Stadium in Miami Gardens is 16.6 miles; ESPN lists Miami's home venue in Miami Gardens). Across typical bowl travel distances of 500–2,000+ miles, this error is negligible.
- **ESPN venue metadata:** ESPN's team endpoint returns each team's current home venue city rather than season-specific temporary venues, which is identical to the campus city for FBS programs in this sample.
- **Great-circle vs actual travel:** Great-circle miles do not distinguish charter flight routing, bus vs air travel, or how many days early a team arrived at the bowl site.
- **Campus-site CFP sample size:** Only 23 of the 487 historical games are non-neutral (`neutral = false`, including 8 campus-site CFP first-round games from 2024–2025), so conclusions specifically about campus-site CFP playoff travel remain sample-limited.
