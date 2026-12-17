#!/usr/bin/env python3
"""Build research/travel-distance/feature.csv and research/travel-distance/current.json.

Pre-registered primary feature:
    x = d(away_campus, game_venue) - d(home_campus, game_venue)
where d(a, b) is the great-circle distance in statute miles (Haversine, R = 3958.7613 mi).
Positive x means the away team travels farther than the home team (favors HOME).
"""
import csv
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"

EARTH_RADIUS_MI = 3958.7613

# Known ESPN API omission: 2019 SoFi Hawai'i Bowl (Aloha Stadium, Honolulu, HI)
MANUAL_GAME_ADDRESS = {
    "401135269": {"city": "Honolulu", "state": "HI", "country": "USA"},
}


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * EARTH_RADIUS_MI * math.asin(math.sqrt(a))


def loc_key(addr: dict) -> str:
    c = (addr.get("city") or "").strip()
    s = (addr.get("state") or "").strip()
    co = (addr.get("country") or "USA").strip()
    return f"{c}|{s}|{co}"


def build_historical():
    history = json.loads((ROOT / "src/data/history.json").read_text())
    gv = json.loads((DATA_DIR / "espn_game_venues.json").read_text())
    tv = json.loads((DATA_DIR / "espn_team_venues.json").read_text())
    gc = json.loads((DATA_DIR / "geocodes.json").read_text())

    rows = []
    details = []
    for g in history:
        gid = str(g["id"])
        v_addr = (gv[gid].get("address") or {})
        if not v_addr.get("city") and gid in MANUAL_GAME_ADDRESS:
            v_addr = MANUAL_GAME_ADDRESS[gid]
        vk = loc_key(v_addr)
        hk = loc_key(tv[str(g["home"]["id"])].get("address") or {})
        ak = loc_key(tv[str(g["away"]["id"])].get("address") or {})

        vc, hc, ac = gc.get(vk), gc.get(hk), gc.get(ak)
        if not (vc and hc and ac):
            rows.append((gid, ""))
            continue

        home_mi = haversine_miles(hc["lat"], hc["lon"], vc["lat"], vc["lon"])
        away_mi = haversine_miles(ac["lat"], ac["lon"], vc["lat"], vc["lon"])
        x = away_mi - home_mi
        rows.append((gid, f"{x:.2f}"))
        details.append({
            "id": gid,
            "season": g["season"],
            "label": g["label"],
            "neutral": g["neutral"],
            "home": g["home"]["name"],
            "away": g["away"]["name"],
            "venue_city": vk,
            "home_miles": round(home_mi, 2),
            "away_miles": round(away_mi, 2),
            "x": round(x, 2),
        })

    out_csv = HERE / "feature.csv"
    with open(out_csv, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "x"])
        w.writerows(rows)

    (DATA_DIR / "game_distances.json").write_text(json.dumps(details, indent=2) + "\n")

    xs = [d["x"] for d in details]
    hms = [d["home_miles"] for d in details]
    ams = [d["away_miles"] for d in details]
    print(f"Wrote {out_csv} ({len(details)}/{len(history)} games covered)")
    print(f"  home_miles: mean={sum(hms)/len(hms):.1f}, median={sorted(hms)[len(hms)//2]:.1f}, max={max(hms):.1f}")
    print(f"  away_miles: mean={sum(ams)/len(ams):.1f}, median={sorted(ams)[len(ams)//2]:.1f}, max={max(ams):.1f}")
    print(f"  x (away-home): mean={sum(xs)/len(xs):.1f}, min={min(xs):.1f}, max={max(xs):.1f}")


def parse_bracket_ts():
    """Parse teams, venues, and slots directly from src/lib/bracket.ts."""
    text = (ROOT / "src/lib/bracket.ts").read_text()

    teams = {}
    team_re = re.compile(
        r't\("(\d+)",\s*(\d+),\s*"([^"]+)",\s*"[^"]+",\s*"([^"]+)",\s*"([^"]+)",\s*"[^"]+",\s*"[^"]+",\s*\{\s*city:\s*"([^"]+)",\s*lat:\s*([-\d.]+),\s*lon:\s*([-\d.]+)'
    )
    for m in team_re.finditer(text):
        tid, seed, school, abbr, conf, city, lat, lon = m.groups()
        teams[tid] = {
            "id": tid,
            "seed": int(seed),
            "name": school,
            "abbr": abbr,
            "conf": conf,
            "city": city,
            "lat": float(lat),
            "lon": float(lon),
        }

    venues = {}
    venue_re = re.compile(
        r'(\w+):\s*\{\s*name:\s*"([^"]+)",\s*city:\s*"([^"]+)",\s*lat:\s*([-\d.]+),\s*lon:\s*([-\d.]+)'
    )
    for m in venue_re.finditer(text):
        key, name, city, lat, lon = m.groups()
        venues[key] = {"key": key, "name": name, "city": city, "lat": float(lat), "lon": float(lon)}

    slots = []
    slot_re = re.compile(
        r'\{\s*id:\s*"([^"]+)",\s*round:\s*"([^"]+)",\s*label:\s*"([^"]+)",\s*espnId:\s*"(\d+)",\s*kickoff:\s*"([^"]+)",\s*venue:\s*V\.(\w+),(?:\s*campusHost:\s*"(\d+)",)?\s*feeds:\s*\[([^\]]+)\]\s*\}'
    )
    for m in slot_re.finditer(text):
        sid, rnd, label, espn_id, kickoff, vkey, host, feeds_raw = m.groups()
        feed_teams = re.findall(r'team:\s*"(\d+)"', feeds_raw)
        slots.append({
            "id": sid,
            "round": rnd,
            "label": label,
            "espnId": espn_id,
            "kickoff": kickoff,
            "venue": venues[vkey],
            "campusHost": host,
            "feed_teams": feed_teams,
        })
    return teams, venues, slots


def build_current():
    teams, venues, slots = parse_bracket_ts()
    assert len(teams) == 12, f"Expected 12 bracket teams, got {len(teams)}"

    # Map each team to its opening scheduled slot
    team_first_slot = {}
    for s in slots:
        for tid in s["feed_teams"]:
            if tid not in team_first_slot:
                team_first_slot[tid] = s

    teams_out = {}
    for tid, t in sorted(teams.items(), key=lambda kv: kv[1]["seed"]):
        s = team_first_slot[tid]
        v = s["venue"]
        first_mi = round(haversine_miles(t["lat"], t["lon"], v["lat"], v["lon"]), 1)
        venue_dists = {
            vkey: round(haversine_miles(t["lat"], t["lon"], vd["lat"], vd["lon"]), 1)
            for vkey, vd in venues.items()
        }
        teams_out[tid] = {
            "id": tid,
            "seed": t["seed"],
            "name": t["name"],
            "abbr": t["abbr"],
            "campus_city": t["city"],
            "lat": t["lat"],
            "lon": t["lon"],
            "opening_slot": s["id"],
            "opening_round": s["round"],
            "opening_venue": f"{v['name']} ({v['city']})",
            "opening_travel_miles": first_mi,
            "miles_to_venue": venue_dists,
        }

    first_round = []
    for s in slots:
        if s["round"] != "R1":
            continue
        home_id, away_id = s["feed_teams"][0], s["feed_teams"][1]
        h, a, v = teams[home_id], teams[away_id], s["venue"]
        home_mi = round(haversine_miles(h["lat"], h["lon"], v["lat"], v["lon"]), 1)
        away_mi = round(haversine_miles(a["lat"], a["lon"], v["lat"], v["lon"]), 1)
        x = round(away_mi - home_mi, 1)
        favored = h if x > 0 else a
        first_round.append({
            "slot": s["id"],
            "espnId": s["espnId"],
            "matchup": f"{h['name']} vs {a['name']}",
            "venue": f"{v['name']} ({v['city']})",
            "home_id": home_id,
            "home": h["name"],
            "home_miles": home_mi,
            "away_id": away_id,
            "away": a["name"],
            "away_miles": away_mi,
            "x": x,
            "favors_id": favored["id"],
            "favors": favored["name"],
        })

    out = {
        "lens": "travel-distance",
        "feature_definition": "x = away_miles - home_miles (great-circle statute miles from campus to game venue; positive favors home)",
        "verdict": "none",
        "note": "Historical backtest verdict is 'none' (corr=+0.0299, perm_p=0.5134, ATS 48.44%). First-round favors below reflect the raw travel-distance feature only (all 4 R1 games are on campus, so the campus host has ~0 travel miles).",
        "teams": teams_out,
        "first_round": first_round,
    }
    out_path = HERE / "current.json"
    out_path.write_text(json.dumps(out, indent=2) + "\n")
    print(f"\nWrote {out_path}")
    for g in first_round:
        print(f"  {g['slot']} {g['matchup']:25s}: home={g['home_miles']:5.1f} mi, away={g['away_miles']:6.1f} mi, x={g['x']:+7.1f} mi -> favors {g['favors']}")


if __name__ == "__main__":
    build_historical()
    build_current()
