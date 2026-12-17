#!/usr/bin/env python3
"""Build script for the `poll-vs-line` lens research.

Fetches (and caches) final pre-bowl regular-season AP and CFP rankings from ESPN's
public rankings API for seasons 2014-2026, computes the pre-registered Poll vs. Line
feature `x` for all 487 games in `src/data/history.json`, writes `feature.csv`,
and computes per-team and first-round matchup values for the 2026-27 CFP bracket
into `current.json`.

Pre-registered primary specification:
  - AP share:  s_AP(i)  = AP_points(i) / max_j AP_points(j)  in [0, 1]  (0 if unranked/no votes)
  - CFP score: s_CFP(i) = (26 - cfp_rank(i)) / 25            in [0.04, 1] if Top 25, else 0
  - Consensus poll rating: s(i) = 0.5 * (s_AP(i) + s_CFP(i)) in [0, 1]
  - Poll-implied neutral edge (home, pts):   poll_edge_home   = 18.0 * (s(home) - s(away))
  - Market neutral edge (home, pts):         market_edge_home = -spreadClose - (0 if neutral else 2.5)
  - Feature: x = market_edge_home - poll_edge_home
    Positive x => Vegas likes HOME more than voters do (AWAY overrated by polls) => favors HOME.
    Negative x => Voters rank HOME higher than Vegas implies (HOME overrated by polls) => favors AWAY.
  - Coverage: blank if both teams have s(home) == 0 and s(away) == 0 (neither ranked nor receiving votes).
"""
import csv
import glob
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
OUT_DIR = Path(__file__).resolve().parent
DATA_DIR = OUT_DIR / "data"

POINTS_PER_POLL_UNIT = 18.0
HOME_FIELD_ADV = 2.5

BRACKET_TEAMS = {
    "61":   {"seed": 1,  "school": "Georgia",     "abbr": "UGA"},
    "254":  {"seed": 2,  "school": "Utah",        "abbr": "UTAH"},
    "87":   {"seed": 3,  "school": "Notre Dame",  "abbr": "ND"},
    "154":  {"seed": 4,  "school": "Wake Forest", "abbr": "WAKE"},
    "251":  {"seed": 5,  "school": "Texas",       "abbr": "TEX"},
    "2633": {"seed": 6,  "school": "Tennessee",   "abbr": "TENN"},
    "2390": {"seed": 7,  "school": "Miami",       "abbr": "MIA"},
    "252":  {"seed": 8,  "school": "BYU",         "abbr": "BYU"},
    "84":   {"seed": 9,  "school": "Indiana",     "abbr": "IU"},
    "2641": {"seed": 10, "school": "Texas Tech",  "abbr": "TTU"},
    "2294": {"seed": 11, "school": "Iowa",        "abbr": "IOWA"},
    "68":   {"seed": 12, "school": "Boise State", "abbr": "BSU"},
}

R1_SLOTS = [
    {"slot": "R1A", "home": "252",  "away": "84",   "neutral": False},
    {"slot": "R1B", "home": "2633", "away": "2294", "neutral": False},
    {"slot": "R1C", "home": "251",  "away": "68",   "neutral": False},
    {"slot": "R1D", "home": "2390", "away": "2641", "neutral": False},
]


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ensure_cached():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for yr in range(2014, 2027):
        existing = list(DATA_DIR.glob(f"espn_rankings_{yr}_reg_wk*.json"))
        if not existing:
            index = fetch_json(
                f"https://site.api.espn.com/apis/site/v2/sports/football/college-football/rankings?seasons={yr}"
            )
            reg_wks = [w for w in index.get("weeks", []) if str(w.get("type")) == "2"]
            wk = reg_wks[-1]["week"]
            data = fetch_json(
                f"https://site.api.espn.com/apis/site/v2/sports/football/college-football/rankings"
                f"?seasons={yr}&seasontypes=2&weeks={wk}"
            )
            (DATA_DIR / f"espn_rankings_{yr}_reg_wk{wk}.json").write_text(json.dumps(data))
        if yr == 2020:
            p20 = DATA_DIR / "espn_rankings_2020_post_wk1.json"
            if not p20.exists():
                data = fetch_json(
                    "https://site.api.espn.com/apis/site/v2/sports/football/college-football/rankings"
                    "?seasons=2020&seasontypes=3&weeks=1"
                )
                p20.write_text(json.dumps(data))


def load_season_polls(yr: int) -> dict:
    files = sorted(DATA_DIR.glob(f"espn_rankings_{yr}_reg_wk*.json"))
    if not files:
        raise FileNotFoundError(f"Missing cached rankings for {yr}")
    raw = json.loads(files[0].read_text())

    ap_share: dict[str, float] = {}
    ap_rank: dict[str, int] = {}
    ap_points: dict[str, float] = {}
    ap_max = 1.0
    ap_date = None
    cfp_rank: dict[str, int] = {}
    cfp_date = None

    for poll in raw.get("rankings", []):
        ptype = poll.get("type")
        if ptype == "ap":
            ap_date = poll.get("date")
            ranks = poll.get("ranks", [])
            if ranks:
                ap_max = max(float(r.get("points", 0) or 0) for r in ranks) or 1.0
            for r in ranks:
                tid = str(r["team"]["id"])
                pts = float(r.get("points", 0) or 0)
                ap_points[tid] = pts
                ap_share[tid] = pts / ap_max
                ap_rank[tid] = int(r["current"])
            for r in poll.get("others", []):
                tid = str(r["team"]["id"])
                pts = float(r.get("points", 0) or 0)
                ap_points[tid] = pts
                ap_share[tid] = pts / ap_max
        elif ptype == "cfp":
            cfp_date = poll.get("date")
            for r in poll.get("ranks", []):
                cfp_rank[str(r["team"]["id"])] = int(r["current"])

    # In 2020, Selection Sunday CFP rankings (2020-12-20, before Dec 21 first bowl)
    # are stored under seasontypes=3&weeks=1 in ESPN's API.
    if yr == 2020:
        raw_post = json.loads((DATA_DIR / "espn_rankings_2020_post_wk1.json").read_text())
        for poll in raw_post.get("rankings", []):
            if poll.get("type") == "cfp":
                cfp_date = poll.get("date")
                cfp_rank = {str(r["team"]["id"]): int(r["current"]) for r in poll.get("ranks", [])}

    return {
        "ap_share": ap_share,
        "ap_rank": ap_rank,
        "ap_points": ap_points,
        "ap_max": ap_max,
        "ap_date": ap_date,
        "cfp_rank": cfp_rank,
        "cfp_date": cfp_date,
    }


def team_poll_rating(polls: dict, tid: str) -> tuple[float, float, float]:
    s_ap = polls["ap_share"].get(tid, 0.0)
    cr = polls["cfp_rank"].get(tid)
    s_cfp = (26.0 - cr) / 25.0 if cr is not None else 0.0
    s_consensus = 0.5 * (s_ap + s_cfp)
    return s_consensus, s_ap, s_cfp


def compute_feature(polls: dict, home_id: str, away_id: str, spread_close: float, neutral: bool) -> float | None:
    s_home, _, _ = team_poll_rating(polls, home_id)
    s_away, _, _ = team_poll_rating(polls, away_id)
    if s_home == 0.0 and s_away == 0.0:
        return None
    poll_edge_home = POINTS_PER_POLL_UNIT * (s_home - s_away)
    market_edge_home = -spread_close - (0.0 if neutral else HOME_FIELD_ADV)
    return round(market_edge_home - poll_edge_home, 4)


def build_history_csv():
    history = json.loads((ROOT / "src/data/history.json").read_text())
    polls_by_yr = {yr: load_season_polls(yr) for yr in range(2014, 2026)}

    rows = []
    covered = 0
    for g in history:
        x = compute_feature(
            polls_by_yr[g["season"]],
            str(g["home"]["id"]),
            str(g["away"]["id"]),
            float(g["spreadClose"]),
            bool(g["neutral"]),
        )
        if x is not None:
            covered += 1
        rows.append((g["id"], "" if x is None else f"{x:.4f}"))

    csv_path = OUT_DIR / "feature.csv"
    with csv_path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "x"])
        w.writerows(rows)
    print(f"Wrote {csv_path}: {covered}/{len(rows)} games covered ({covered / len(rows):.1%})")


def build_current_json():
    polls26 = load_season_polls(2026)
    seed = json.loads((ROOT / "src/data/seed.json").read_text())
    odds = seed["odds"]

    teams_out = {}
    for tid, meta in BRACKET_TEAMS.items():
        s_cons, s_ap, s_cfp = team_poll_rating(polls26, tid)
        teams_out[tid] = {
            "seed": meta["seed"],
            "school": meta["school"],
            "abbr": meta["abbr"],
            "apRank": polls26["ap_rank"].get(tid),
            "apPoints": polls26["ap_points"].get(tid, 0.0),
            "apShare": round(s_ap, 4),
            "cfpRank": polls26["cfp_rank"].get(tid),
            "cfpScore": round(s_cfp, 4),
            "pollRating": round(s_cons, 4),
            "pollStrengthPts": round(POINTS_PER_POLL_UNIT * s_cons, 2),
        }

    r1_out = []
    for m in R1_SLOTS:
        slot = m["slot"]
        hid, aid = m["home"], m["away"]
        home_spread = float(odds[slot]["spreads"][hid]["current"])
        s_home, _, _ = team_poll_rating(polls26, hid)
        s_away, _, _ = team_poll_rating(polls26, aid)
        poll_edge_home = round(POINTS_PER_POLL_UNIT * (s_home - s_away), 2)
        market_edge_home = round(-home_spread - (0.0 if m["neutral"] else HOME_FIELD_ADV), 2)
        x = round(market_edge_home - poll_edge_home, 4)
        favored_id = hid if x > 0 else aid
        favored_meta = BRACKET_TEAMS[favored_id]
        r1_out.append({
            "slot": slot,
            "homeId": hid,
            "home": BRACKET_TEAMS[hid]["school"],
            "awayId": aid,
            "away": BRACKET_TEAMS[aid]["school"],
            "neutral": m["neutral"],
            "homeSpread": home_spread,
            "marketNeutralEdgeHome": market_edge_home,
            "pollImpliedEdgeHome": poll_edge_home,
            "x": x,
            "favorsId": favored_id,
            "favors": favored_meta["school"],
            "interpretation": (
                f"Vegas rates {BRACKET_TEAMS[hid]['school']} {abs(x):.2f} pts stronger than polls imply "
                f"(polls overrate {BRACKET_TEAMS[aid]['school']})"
                if x > 0
                else f"Polls rate {BRACKET_TEAMS[hid]['school']} {abs(x):.2f} pts higher than Vegas implies "
                f"(polls overrate {BRACKET_TEAMS[hid]['school']})"
            ),
        })

    out = {
        "season": 2026,
        "rankingsDate": polls26["ap_date"],
        "specification": {
            "formula": "x = (-spreadClose - hfa) - 18.0 * (pollRating_home - pollRating_away)",
            "hfaNonNeutral": HOME_FIELD_ADV,
            "pointsPerPollUnit": POINTS_PER_POLL_UNIT,
            "signConvention": "positive favors home team; negative favors away team",
        },
        "teams": teams_out,
        "firstRound": r1_out,
    }
    out_path = OUT_DIR / "current.json"
    out_path.write_text(json.dumps(out, indent=2) + "\n")
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    ensure_cached()
    build_history_csv()
    build_current_json()
