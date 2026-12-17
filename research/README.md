# Lens research

Each candidate lens lives in `research/<slug>/` on its own `research/<slug>` branch:

- a script that collects the data and builds `feature.csv` (`id,x`, positive x favors the home team)
- `results.json` from `python3 research/harness.py research/<slug>/feature.csv --out research/<slug>/results.json`
- `current.json` with the feature for the 12 teams in the 2026-27 bracket
- `README.md` with the hypothesis, data sources, findings and caveats

`harness.py` runs the same leave-one-season-out backtest on every lens, against the Vegas closing line on 487 bowl and playoff games (2014–2025):

| Verdict | Meaning |
|---|---|
| `edge` | Picks against the spread at or above the 52.4% break-even, with p < 0.10, and the feature correlates with the ATS residual at permutation p < 0.05 |
| `weak` | The feature carries some signal (permutation p < 0.10, or it improves log loss over the spread alone by more than 0.003), but not enough to beat the spread |
| `none` | No measurable signal beyond the line |
| `insufficient-data` | The feature covers less than 60% of games |
