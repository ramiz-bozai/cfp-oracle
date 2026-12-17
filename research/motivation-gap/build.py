#!/usr/bin/env python3
"""Collect pre-game AP rankings and FBS bowl history from ESPN public APIs,
build the pre-registered `motivation-gap` lens feature for all 487 games in
src/data/history.json, and compute 2026-27 CFP bracket values in current.json.

Pre-registered primary specification (chosen before running any backtest):
  For each team t in season s, game g:
    ap_score(rank) = max(0, 26 - rank) if 1 <= rank <= 25 else 0
    exp_delta(t, s) = (ap_prebowl_score - ap_preseason_score) / 25.0   in [-1, 1]
    bowl_hunger(t, s) = (5 - prior_5yr_bowls(t, s)) / 5.0              in [0, 1]
    consolation_penalty(t, s, g) =
        ap_preseason_score / 25.0  if g is NOT a CFP game (cfp is None)
        0.0                        if g IS a CFP game
    motivation(t, s, g) = exp_delta + bowl_hunger - consolation_penalty

  Game feature (positive favors HOME team):
    x = motivation(home) - motivation(away)

All inputs are strictly pre-game (August preseason AP poll, December pre-bowl
AP poll predating all bowl kickoffs, and completed bowls in seasons [s-5, s-1]).
"""

import csv
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
OUT_DIR = Path(__file__).resolve().parent
DATA_DIR = OUT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

USER_AGENT = "Mozilla/5.0 (cfp-oracle research; motivation-gap)"

# 2026-27 CFP bracket teams and first-round matchups (from src/lib/bracket.ts)
BRACKET_TEAMS = [
    {"id": "61", "seed": 1, "name": "Georgia", "abbr": "UGA"},
    {"id": "254", "seed": 2, "name": "Utah", "abbr": "UTAH"},
    {"id": "87", "seed": 3, "name": "Notre Dame", "abbr": "ND"},
    {"id": "154", "seed": 4, "name": "Wake Forest", "abbr": "WAKE"},
    {"id": "251", "seed": 5, "name": "Texas", "abbr": "TEX"},
    {"id": "2633", "seed": 6, "name": "Tennessee", "abbr": "TENN"},
    {"id": "2390", "seed": 7, "name": "Miami", "abbr": "MIA"},
    {"id": "252", "seed": 8, "name": "BYU", "abbr": "BYU"},
    {"id": "84", "seed": 9, "name": "Indiana", "abbr": "IU"},
    {"id": "2641", "seed": 10, "name": "Texas Tech", "abbr": "TTU"},
    {"id": "2294", "seed": 11, "name": "Iowa", "abbr": "IOWA"},
    {"id": "68", "seed": 12, "name": "Boise State", "abbr": "BSU"},
]

FIRST_ROUND_GAMES = [
    {"slot": "R1A", "espnId": "401874295", "home": "252", "away": "84", "label": "BYU vs Indiana"},
    {"slot": "R1B", "espnId": "401874296", "home": "2633", "away": "2294", "label": "Tennessee vs Iowa"},
    {"slot": "R1C", "espnId": "401874297", "home": "251", "away": "68", "label": "Texas vs Boise State"},
    {"slot": "R1D", "espnId": "401874298", "home": "2390", "away": "2641", "label": "Miami vs Texas Tech"},
]


def fetch_json(url: str, retries: int = 4) -> dict:
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=25) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            if attempt == retries - 1:
                raise RuntimeError(f"Failed to fetch {url}: {exc}") from exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Unreachable fetch failure for {url}")


def extract_ap_poll(payload: dict) -> dict | None:
    for poll in payload.get("rankings", []):
        if poll.get("type") == "ap" and poll.get("ranks"):
            ranks = {}
            for entry in poll["ranks"]:
                tid = str(entry["team"]["id"])
                ranks[tid] = {
                    "rank": int(entry["current"]),
                    "team": entry["team"].get("nickname") or entry["team"].get("name", ""),
                    "points": entry.get("points"),
                }
            return {
                "name": poll.get("name"),
                "date": poll.get("date"),
                "occurrence": poll.get("occurrence"),
                "ranks": ranks,
            }
    return None


def collect_rankings() -> dict:
    """Collect and cache preseason and final pre-bowl AP Top 25 for 2014-2026."""
    cache_path = DATA_DIR / "ap_rankings_2014_2026.json"
    if cache_path.exists():
        return json.loads(cache_path.read_text())

    out = {}
    for yr in range(2014, 2027):
        pre = None
        for st, wk in [(1, 1), (2, 1)]:
            url = (
                "https://site.api.espn.com/apis/site/v2/sports/football/"
                f"college-football/rankings?seasons={yr}&weeks={wk}&seasontypes={st}"
            )
            ap = extract_ap_poll(fetch_json(url))
            if ap:
                pre = {"seasontype": st, "week": wk, "url": url, **ap}
                break
        if pre is None:
            raise RuntimeError(f"Missing preseason AP poll for {yr}")

        prebowl = None
        for wk in range(17, 13, -1):
            url = (
                "https://site.api.espn.com/apis/site/v2/sports/football/"
                f"college-football/rankings?seasons={yr}&weeks={wk}&seasontypes=2"
            )
            ap = extract_ap_poll(fetch_json(url))
            if ap:
                prebowl = {"seasontype": 2, "week": wk, "url": url, **ap}
                break
        if prebowl is None:
            raise RuntimeError(f"Missing pre-bowl AP poll for {yr}")

        out[str(yr)] = {"preseason": pre, "prebowl": prebowl}
        print(
            f"[rankings {yr}] pre={pre['occurrence'].get('displayValue')} ({pre['date']}) | "
            f"prebowl={prebowl['occurrence'].get('displayValue')} ({prebowl['date']})",
            flush=True,
        )

    cache_path.write_text(json.dumps(out, indent=2) + "\n")
    return out


def collect_bowl_history(history_games: list) -> dict:
    """Collect and cache completed FBS bowl participants per season for 2009-2025."""
    cache_path = DATA_DIR / "bowl_appearances_2009_2025.json"
    if cache_path.exists():
        return json.loads(cache_path.read_text())

    # Index history.json bowl teams by season as ground-truth floor for 2014-2025
    hist_by_season: dict[int, set[str]] = {}
    for g in history_games:
        s = int(g["season"])
        hist_by_season.setdefault(s, set()).add(str(g["home"]["id"]))
        hist_by_season[s].add(str(g["away"]["id"]))

    out = {}
    for yr in range(2009, 2026):
        url = (
            "https://site.api.espn.com/apis/site/v2/sports/football/"
            f"college-football/scoreboard?dates={yr}&seasontype=3&week=1&groups=80&limit=100"
        )
        payload = fetch_json(url)
        teams: set[str] = set()
        completed_events = 0
        for ev in payload.get("events", []):
            if ev.get("season", {}).get("year") != yr:
                continue
            status = ev.get("status", {}).get("type", {})
            if not status.get("completed", False):
                continue
            completed_events += 1
            for comp in ev.get("competitions", []):
                for team_entry in comp.get("competitors", []):
                    tid = str(team_entry.get("team", {}).get("id", ""))
                    if tid:
                        teams.add(tid)
        # Union with history.json participants for 2014-2025
        teams |= hist_by_season.get(yr, set())
        out[str(yr)] = {
            "url": url,
            "completed_events": completed_events,
            "team_ids": sorted(teams, key=lambda x: int(x) if x.isdigit() else 0),
        }
        print(f"[bowls {yr}] completed_events={completed_events}, unique_teams={len(teams)}", flush=True)

    cache_path.write_text(json.dumps(out, indent=2) + "\n")
    return out


def ap_score(rank: int | None) -> float:
    if rank is None or rank < 1 or rank > 25:
        return 0.0
    return float(26 - rank)


def team_components(
    team_id: str,
    season: int,
    is_cfp: bool,
    rankings: dict,
    bowls: dict,
) -> dict:
    yr_r = rankings[str(season)]
    pre_entry = yr_r["preseason"]["ranks"].get(team_id)
    fin_entry = yr_r["prebowl"]["ranks"].get(team_id)
    pre_rank = pre_entry["rank"] if pre_entry else None
    fin_rank = fin_entry["rank"] if fin_entry else None

    pre_sc = ap_score(pre_rank)
    fin_sc = ap_score(fin_rank)
    exp_delta = (fin_sc - pre_sc) / 25.0

    prior_5yr = sum(
        1
        for prev_yr in range(season - 5, season)
        if team_id in bowls[str(prev_yr)]["team_ids"]
    )
    bowl_hunger = (5 - prior_5yr) / 5.0
    consolation_penalty = 0.0 if is_cfp else (pre_sc / 25.0)
    motivation = exp_delta + bowl_hunger - consolation_penalty

    return {
        "preseason_ap_rank": pre_rank,
        "prebowl_ap_rank": fin_rank,
        "exp_delta": round(exp_delta, 4),
        "prior_5yr_bowls": prior_5yr,
        "bowl_hunger": round(bowl_hunger, 4),
        "consolation_penalty": round(consolation_penalty, 4),
        "motivation": round(motivation, 4),
    }


def main():
    history = json.loads((ROOT / "src/data/history.json").read_text())
    rankings = collect_rankings()
    bowls = collect_bowl_history(history)

    # Verify strict pre-game ordering (no lookahead)
    for yr in range(2014, 2026):
        yr_games = [g for g in history if int(g["season"]) == yr]
        earliest = min(g["date"] for g in yr_games)
        pb_date = rankings[str(yr)]["prebowl"]["date"]
        if pb_date and pb_date >= earliest:
            raise RuntimeError(f"Lookahead violation in {yr}: prebowl={pb_date} >= earliest={earliest}")

    # Build primary feature.csv
    feature_path = OUT_DIR / "feature.csv"
    rows = []
    # Also collect ablation specs for transparent reporting in README
    ablations = {
        "primary": [],
        "exp_delta_only": [],
        "bowl_hunger_only": [],
        "consolation_only": [],
        "exp_plus_hunger": [],
    }

    for g in history:
        s = int(g["season"])
        is_cfp = g.get("cfp") is not None
        h = team_components(str(g["home"]["id"]), s, is_cfp, rankings, bowls)
        a = team_components(str(g["away"]["id"]), s, is_cfp, rankings, bowls)

        x = round(h["motivation"] - a["motivation"], 6)
        rows.append((g["id"], x))
        ablations["primary"].append((g["id"], x))
        ablations["exp_delta_only"].append((g["id"], round(h["exp_delta"] - a["exp_delta"], 6)))
        ablations["bowl_hunger_only"].append((g["id"], round(h["bowl_hunger"] - a["bowl_hunger"], 6)))
        ablations["consolation_only"].append((g["id"], round((-h["consolation_penalty"]) - (-a["consolation_penalty"]), 6)))
        ablations["exp_plus_hunger"].append((g["id"], round((h["exp_delta"] + h["bowl_hunger"]) - (a["exp_delta"] + a["bowl_hunger"]), 6)))

    with open(feature_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "x"])
        for gid, x in rows:
            w.writerow([gid, f"{x:.6f}"])
    print(f"Wrote {len(rows)} rows to {feature_path}")

    # Evaluate ablations using research/harness.py without modifying it
    sys.path.insert(0, str(ROOT / "research"))
    import harness

    ablation_summary = {}
    for name, pairs in ablations.items():
        tmp_csv = DATA_DIR / f"ablation_{name}.csv"
        with open(tmp_csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "x"])
            for gid, x in pairs:
                w.writerow([gid, f"{x:.6f}"])
        res = harness.run(harness.load(tmp_csv))
        ablation_summary[name] = res
        print(
            f"[ablation {name:18s}] corr={res['corr_with_ats_residual']:+.4f} "
            f"perm_p={res['perm_p']:.4f} ats={res['ats_acc']} ({res['ats_n']}) "
            f"top3={res['top_tercile_ats_acc']} ll_gain={res['logloss_gain']:+.5f} "
            f"flips={res['flips']} verdict={res['verdict']}"
        )

    (DATA_DIR / "ablations.json").write_text(json.dumps(ablation_summary, indent=2) + "\n")

    # Compute 2026-27 CFP bracket current.json
    seed_data = json.loads((ROOT / "src/data/seed.json").read_text())
    odds = seed_data.get("odds", {})

    team_vals = {}
    for t in BRACKET_TEAMS:
        comp = team_components(t["id"], 2026, is_cfp=True, rankings=rankings, bowls=bowls)
        team_vals[t["id"]] = {
            "id": t["id"],
            "seed": t["seed"],
            "name": t["name"],
            "abbr": t["abbr"],
            **comp,
        }

    r1_matchups = []
    for m in FIRST_ROUND_GAMES:
        h = team_vals[m["home"]]
        a = team_vals[m["away"]]
        x = round(h["motivation"] - a["motivation"], 4)
        if x > 0:
            favored_id, favored_name = h["id"], h["name"]
        elif x < 0:
            favored_id, favored_name = a["id"], a["name"]
        else:
            favored_id, favored_name = None, "Even"

        slot_odds = odds.get(m["slot"], {})
        home_spread = slot_odds.get("spreads", {}).get(m["home"], {}).get("current")

        r1_matchups.append({
            "slot": m["slot"],
            "espnId": m["espnId"],
            "label": m["label"],
            "home": {"id": h["id"], "name": h["name"], "seed": h["seed"], "motivation": h["motivation"]},
            "away": {"id": a["id"], "name": a["name"], "seed": a["seed"], "motivation": a["motivation"]},
            "home_spread": home_spread,
            "x": x,
            "favored_id": favored_id,
            "favored_team": favored_name,
        })

    current_out = {
        "season": 2026,
        "slug": "motivation-gap",
        "preseason_poll_date": rankings["2026"]["preseason"]["date"],
        "prebowl_poll_date": rankings["2026"]["prebowl"]["date"],
        "note": "All 12 bracket teams are in the CFP, so consolation_penalty = 0; motivation reflects expectation delta (pre-bowl vs preseason AP rank) plus 5-year bowl novelty/hunger.",
        "teams": team_vals,
        "first_round": r1_matchups,
    }
    current_path = OUT_DIR / "current.json"
    current_path.write_text(json.dumps(current_out, indent=2) + "\n")
    print(f"Wrote {current_path}")


if __name__ == "__main__":
    main()
