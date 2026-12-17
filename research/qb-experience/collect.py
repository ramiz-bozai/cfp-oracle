#!/usr/bin/env python3
"""Collect and cache starting QBs and pre-game career gamelogs for all 487 bowl games
in src/data/history.json using public ESPN APIs.

Outputs cached under research/qb-experience/data/:
  - games_qbs.json: starting QB (identified from first QB pass/sack/run in play-by-play,
    falling back to primary passer in boxscore) for home and away teams in each game.
  - athletes_gamelogs.json: per-athlete career game logs (date, season, passing/rushing
    attempts) strictly sufficient to compute pre-kickoff experience with zero lookahead.
"""
import concurrent.futures
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; cfp-oracle-research/1.0)"}


def fetch_json(url, retries=4, timeout=15):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if attempt == retries - 1:
                raise
            time.sleep(0.5 * (attempt + 1))
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(0.5 * (attempt + 1))
    return None


def parse_c_att(s):
    if not s or "/" not in s:
        return 0, 0
    parts = s.split("/")
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        return 0, 0


def parse_int(val):
    if val is None:
        return 0
    s = str(val).replace(",", "").strip()
    if not s or s == "--":
        return 0
    try:
        return int(float(s))
    except ValueError:
        return 0


def strip_suffix(name):
    parts = name.strip().split()
    if len(parts) >= 3 and parts[-1].rstrip(".") in ("Jr", "Sr", "II", "III", "IV", "V"):
        return " ".join(parts[:-1])
    return name.strip()


def extract_team_qb(summary, team_id):
    """Identify the starting QB for team_id in a bowl game summary."""
    team_id = str(team_id)
    box_players = summary.get("boxscore", {}).get("players", [])
    passers = []
    for tp in box_players:
        if str(tp.get("team", {}).get("id")) != team_id:
            continue
        for cat in tp.get("statistics", []):
            if cat.get("name") != "passing":
                continue
            labels = cat.get("labels", [])
            catt_idx = labels.index("C/ATT") if "C/ATT" in labels else 0
            for a in cat.get("athletes", []):
                ath = a.get("athlete", {})
                stats = a.get("stats", [])
                cmp_, att = parse_c_att(stats[catt_idx]) if catt_idx < len(stats) else (0, 0)
                if ath.get("id"):
                    passers.append({
                        "id": str(ath["id"]),
                        "name": ath.get("displayName", ""),
                        "cmp": cmp_,
                        "att": att,
                    })

    if not passers:
        return None

    passers_sorted = sorted(passers, key=lambda x: (-x["att"], -x["cmp"]))
    primary = passers_sorted[0]

    # Candidate QBs for play-by-play starter detection:
    # Filter out 1-attempt trick passers if another passer has >= 5 attempts
    if primary["att"] >= 5:
        candidates = [p for p in passers_sorted if p["att"] >= 2]
    else:
        candidates = passers_sorted

    # Scan chronological drives for this team to find who threw the first pass or took the first sack
    drives = summary.get("drives", {}).get("previous", [])
    starter = None
    for dr in drives:
        if str(dr.get("team", {}).get("id")) != team_id:
            continue
        for play in dr.get("plays", []):
            txt = play.get("text") or ""
            ptype = (play.get("type", {}).get("text") or "").lower()
            if "kickoff" in ptype or "punt" in ptype or "timeout" in ptype:
                continue
            for cand in candidates:
                nm = cand["name"]
                nm_base = strip_suffix(nm)
                if not nm:
                    continue
                if (
                    f"{nm} pass " in txt
                    or f"{nm} sacked" in txt
                    or f"{nm_base} pass " in txt
                    or f"{nm_base} sacked" in txt
                ):
                    starter = cand
                    break
            if starter is not None:
                break
        if starter is not None:
            break

    if starter is not None:
        return {
            "id": starter["id"],
            "name": starter["name"],
            "bowl_att": starter["att"],
            "method": "pbp_starter",
            "primary_id": primary["id"],
            "primary_name": primary["name"],
            "primary_att": primary["att"],
        }
    return {
        "id": primary["id"],
        "name": primary["name"],
        "bowl_att": primary["att"],
        "method": "boxscore_primary",
        "primary_id": primary["id"],
        "primary_name": primary["name"],
        "primary_att": primary["att"],
    }


def fetch_game_qbs(game):
    gid = str(game["id"])
    url = f"https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event={gid}"
    summary = fetch_json(url)
    if not summary:
        return {"id": gid, "season": game["season"], "date": game["date"], "home_qb": None, "away_qb": None, "error": "missing_summary"}
    home_qb = extract_team_qb(summary, game["home"]["id"])
    away_qb = extract_team_qb(summary, game["away"]["id"])
    return {
        "id": gid,
        "season": game["season"],
        "date": game["date"],
        "home_id": str(game["home"]["id"]),
        "home_name": game["home"]["name"],
        "away_id": str(game["away"]["id"]),
        "away_name": game["away"]["name"],
        "home_qb": home_qb,
        "away_qb": away_qb,
    }


def fetch_athlete_gamelogs(aid, max_season):
    """Fetch career passing/rushing gamelogs for athlete up through max_season."""
    stats_url = f"https://site.web.api.espn.com/apis/common/v3/sports/football/college-football/athletes/{aid}/stats"
    stats_data = fetch_json(stats_url)
    seasons = set()
    if stats_data and isinstance(stats_data, dict):
        for cat in stats_data.get("categories", []):
            if cat.get("name") in ("passing", "rushing"):
                for row in cat.get("statistics", []):
                    yr = row.get("season", {}).get("year")
                    if yr and int(yr) <= max_season:
                        seasons.add(int(yr))
    seasons.add(int(max_season))

    games_by_id = {}
    for yr in sorted(seasons):
        gl_url = f"https://site.web.api.espn.com/apis/common/v3/sports/football/college-football/athletes/{aid}/gamelog?season={yr}"
        gl = fetch_json(gl_url)
        if not gl or not isinstance(gl, dict):
            continue
        names = gl.get("names", [])
        events_meta = gl.get("events", {})
        if not isinstance(events_meta, dict):
            continue

        def idx_of(name):
            return names.index(name) if name in names else None

        i_att = idx_of("passingAttempts")
        i_cmp = idx_of("completions")
        i_yds = idx_of("passingYards")
        i_car = idx_of("rushingAttempts")
        i_ryds = idx_of("rushingYards")

        for st in gl.get("seasonTypes", []):
            for cat in st.get("categories", []):
                for ev in cat.get("events", []):
                    eid = str(ev.get("eventId", ""))
                    if not eid:
                        continue
                    meta = events_meta.get(eid, {})
                    gdate = meta.get("gameDate", "")
                    st_arr = ev.get("stats", [])
                    att = parse_int(st_arr[i_att]) if i_att is not None and i_att < len(st_arr) else 0
                    cmp_ = parse_int(st_arr[i_cmp]) if i_cmp is not None and i_cmp < len(st_arr) else 0
                    yds = parse_int(st_arr[i_yds]) if i_yds is not None and i_yds < len(st_arr) else 0
                    car = parse_int(st_arr[i_car]) if i_car is not None and i_car < len(st_arr) else 0
                    ryds = parse_int(st_arr[i_ryds]) if i_ryds is not None and i_ryds < len(st_arr) else 0
                    games_by_id[eid] = {
                        "eventId": eid,
                        "gameDate": gdate,
                        "season": yr,
                        "att": att,
                        "cmp": cmp_,
                        "yds": yds,
                        "car": car,
                        "ryds": ryds,
                    }

    games_list = sorted(games_by_id.values(), key=lambda x: (x["gameDate"], x["eventId"]))
    return {
        "athlete_id": str(aid),
        "seasons_queried": sorted(seasons),
        "games": games_list,
    }


def main():
    history = json.loads((ROOT / "src/data/history.json").read_text())
    print(f"Loaded {len(history)} games from history.json", flush=True)

    games_qbs_path = DATA_DIR / "games_qbs.json"
    if games_qbs_path.exists():
        games_qbs = json.loads(games_qbs_path.read_text())
        print(f"Loaded cached {len(games_qbs)} games from {games_qbs_path}", flush=True)
    else:
        games_qbs = {}

    missing_games = [g for g in history if str(g["id"]) not in games_qbs]
    if missing_games:
        print(f"Fetching {len(missing_games)} bowl game summaries...", flush=True)
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
            futs = {ex.submit(fetch_game_qbs, g): g for g in missing_games}
            for fut in concurrent.futures.as_completed(futs):
                g = futs[fut]
                try:
                    res = fut.result()
                except Exception as e:
                    res = {"id": str(g["id"]), "season": g["season"], "date": g["date"], "home_qb": None, "away_qb": None, "error": str(e)}
                games_qbs[str(g["id"])] = res
                done += 1
                if done % 50 == 0 or done == len(missing_games):
                    print(f"  Games fetched: {done}/{len(missing_games)}", flush=True)
                    games_qbs_path.write_text(json.dumps(games_qbs, indent=1))
        games_qbs_path.write_text(json.dumps(games_qbs, indent=1))

    # Collect unique athlete IDs and max season needed
    athlete_max_season = {}
    both_found = 0
    pbp_diff = 0
    for g in history:
        rec = games_qbs.get(str(g["id"]), {})
        hq = rec.get("home_qb")
        aq = rec.get("away_qb")
        if hq and aq:
            both_found += 1
        for q in (hq, aq):
            if q and q.get("id"):
                aid = str(q["id"])
                athlete_max_season[aid] = max(athlete_max_season.get(aid, 0), int(g["season"]))
                if q.get("id") != q.get("primary_id"):
                    pbp_diff += 1

    print(f"Both QBs identified: {both_found}/{len(history)} ({both_found/len(history):.1%})", flush=True)
    print(f"Unique QBs: {len(athlete_max_season)}, PBP starter != primary passer: {pbp_diff}", flush=True)

    gamelogs_path = DATA_DIR / "athletes_gamelogs.json"
    if gamelogs_path.exists():
        gamelogs = json.loads(gamelogs_path.read_text())
        print(f"Loaded cached {len(gamelogs)} athletes from {gamelogs_path}", flush=True)
    else:
        gamelogs = {}

    missing_athletes = [
        (aid, max_s) for aid, max_s in athlete_max_season.items()
        if aid not in gamelogs
        or gamelogs[aid].get("error")
        or max(gamelogs[aid].get("seasons_queried", [0])) < max_s
    ]
    if missing_athletes:
        print(f"Fetching career gamelogs for {len(missing_athletes)} unique QBs...", flush=True)
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(fetch_athlete_gamelogs, aid, max_s): aid for aid, max_s in missing_athletes}
            for fut in concurrent.futures.as_completed(futs):
                aid = futs[fut]
                try:
                    res = fut.result()
                except Exception as e:
                    res = {"athlete_id": aid, "seasons_queried": [], "games": [], "error": str(e)}
                gamelogs[aid] = res
                done += 1
                if done % 50 == 0 or done == len(missing_athletes):
                    print(f"  Athletes fetched: {done}/{len(missing_athletes)}", flush=True)
                    gamelogs_path.write_text(json.dumps(gamelogs))
        gamelogs_path.write_text(json.dumps(gamelogs))

    print("Collection complete.", flush=True)


if __name__ == "__main__":
    main()
