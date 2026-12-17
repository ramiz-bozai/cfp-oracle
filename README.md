<div align="center">

# The Oracle

### The 2026-27 College Football Playoff bracket is set. Pick a lens and watch it fill itself out.

Nine prediction lenses · an Edge Board of lens-vs-market disagreements · an Unanchored mode that takes Vegas out of the math

![The Oracle](docs/hero.png)

</div>

---

## What it is

Most bracket sites rank teams. The Oracle starts from the bracket that is already set: 12 teams, 11 games. You pick a **lens**, a specific theory of how football games are won, and the app plays out every game. Winners advance through the first round, quarterfinals and semifinals to a champion in Las Vegas.

Each pick can be explained. Tap any game to see the factors behind it, worth so many points each, along with the weather, the r/CFB quotes, the ESPN headlines or the historical twins that drove the call.

![Bracket](docs/bracket.png)

## The lenses

### Signal lenses: real-world predictive signals, backtested on 487 bowl and playoff games (2014–2025)

| Lens | Theory | Track record |
|---|---|---|
| **Smart Money** | Follow the sharps: reverse line movement, ticket vs. money splits, Kalshi vs. sportsbook prices, futures drift on Kalshi and Polymarket | 57.5% against the spread on line moves of 1.5+ pts |
| **Luck Regression** | Fade the fortunate: actual vs. points-based expected wins, record in one-score games, fumble-recovery luck | 62.8% straight up |
| **Rest vs. Rust** | Rhythm beats rest: days off, quarterfinal bye rust, first-round momentum | 63.8% straight up |
| **Déjà Vu** | History rhymes: nearest-neighbor search for the 40 most similar past bowl and playoff matchups | 64.7% straight up |
| **Distraction Index** | Chaos in the building: coach departures, coordinator moves, opt-outs, eligibility fights, portal exits from the last 3 weeks of ESPN news | Untested (no news archive) |
| **Chaos Lens** | Embrace variance: a fitted upset profile (underdog 4th-down aggression and margin swings vs. pass-happy, turnover-prone, high-tempo favorites) | 64.1% straight up (out-of-sample by season) |
| **QB Experience** | Trust the veteran: gap in career starts between the starting quarterbacks | 54.9% against the spread (Research Lab, borderline) |
| **Coaching Turmoil** | Who's on the headset: interim or departing head coaches, coordinators poached for head jobs | 54.5% against the spread, 58.2% in its strongest third |
| **Kickoff Weather** | Out of their element: how far below its own December normal each team plays outdoors | 59.5% against the spread in its strongest third, 52.4% overall |

For reference, the Vegas closing favorite picked **62.8–63.2%** of winners on the same games. The app shows each lens's record honestly, including where it doesn't beat the market.

### Vibe lenses: original, heuristic

| Lens | Theory |
|---|---|
| **Crowd Sentiment** | r/CFB mood and comment volume from the last 7 days, plus betting-line movement |
| **Weather Wizard** | Real forecasts at each venue: cold, heat, wind, rain, domes, altitude, body clock and travel miles |
| **Style Clash** | Unit vs. unit: run game vs. run defense, passing vs. coverage, trench pressure, ball security, third downs, discipline |

### Research Lab

The `/lab` page shows 15 candidate lenses, each researched and backtested by its own Devin with the same leave-one-season-out harness against the Vegas closing line ([research/README.md](research/README.md)). Two showed a borderline edge and one a weak signal. Those three are in the app. The other 12 showed no edge. Each lens's data, scripts and results are on its own `research/<lens>` branch.

## Features

- **Animated bracket fill:** each lens fills the bracket game by game, and results carry forward to later rounds.
- **Game drawer:** tap a game for a factor-by-factor breakdown of the points, plus the weather, quotes, headlines or historical twins.
- **Title odds:** each lens's championship probability for all 12 teams, next to the Kalshi and Polymarket title markets.
- **Edge Board:** ranks the biggest gaps between a lens and the market. Tap a card to jump to that lens and game.
- **Unanchored mode:** the signal lenses normally start from the betting line and adjust it, which makes them accurate but means they mostly agree with Vegas. Toggle **Unanchored** to remove the line so each lens picks on its own signal alone. A **Distance from Vegas** meter on each card shows the average gap from market win odds and how many picks flip. Unanchored picks are bolder and are not backtested.

![Edge Board](docs/edge-board.png)

## Data sources

All sources are public and need no API keys.

| Source | Used for |
|---|---|
| ESPN public APIs | Teams, schedules, season stats, odds, news, and historical bowl/playoff results |
| Action Network | Sportsbook spreads, opening lines, ticket and money splits |
| Kalshi · Polymarket | Game and championship market prices |
| Open-Meteo | Venue forecasts |
| Arctic Shift (PullPush fallback) | r/CFB posts and comments mirror |

Core data (odds, markets, news, weather) refreshes in the background every 30 minutes and sentiment every 3 hours. If a source fails, the last good data is kept.

## Getting started

Requires Node.js 20+.

```bash
npm install
npm run dev        # http://localhost:3000
```

Production:

```bash
npm run build
npm run start
```

### Scripts

```bash
npx tsx scripts/refresh.ts                    # refresh the bundled seed snapshot (src/data/seed.json)
npx tsx scripts/refresh.ts --skip-sentiment   # same, without r/CFB
npx tsx scripts/build-history.ts              # rebuild the 2014–2025 bowl/playoff dataset (src/data/history.json)
```

### Environment variables (optional)

| Variable | Purpose |
|---|---|
| `CFP_DATA_DIR` | Where the live data cache is written (default `~/.cfp-oracle`) |
| `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` | Use the official Reddit API instead of the public mirror |

## Project structure

```
src/
  app/                 Next.js App Router page, layout and global styles
  components/
    OracleApp.tsx      Lens picker, bracket, title odds, Edge Board, Unanchored toggle
    GameDrawer.tsx     Per-game factor breakdown
    theme.ts           Lens metadata, copy and accent colors
  lib/
    bracket.ts         The 12-team field and bracket slots
    engines.ts         Crowd, Weather and Style engines; bracket propagation
    lenses.ts          Smart Money, Luck, Rest, Déjà Vu, Distraction, Chaos, QB Experience, Coaching Turmoil and Kickoff Weather lenses
    marketRatings.ts   Team ratings implied by spreads and title markets
    features.ts        Team feature extraction shared by lenses and backtests
    view.ts            Results, Edge Board and distance-from-Vegas per mode
    data.ts            Snapshot cache and background refresh
    sources/           ESPN, markets, news, Reddit and weather clients
  data/
    seed.json          Bundled snapshot so the app works offline
    history.json       487 bowl/playoff games used by Déjà Vu and Chaos
    research.json      Research Lab results and the inputs for the three Lab lenses
scripts/               Seed refresh and history builder
```

## Built with

Next.js 15 · React 19 · TypeScript · Framer Motion

## Disclaimer

For entertainment. Not betting advice.
