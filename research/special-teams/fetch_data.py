#!/usr/bin/env python3
"""Fetch and cache ESPN regular-season (types/2) special teams statistics.

Covers every (season, team_id) appearing in src/data/history.json (2014-2025)
plus the 12 teams in the 2026-27 CFP bracket (from src/data/seed.json).

Using types/2 ensures strictly regular-season (+ conference championship) stats,
with zero postseason/bowl lookahead.
"""
import argparse
import concurrent.futures
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
OUT_DIR = Path(__file__).resolve().parent / "data"
CACHE_FILE = OUT_DIR / "espn_stats.json"

KEEP_CATEGORIES = {"kicking", "punting", "returning"}
EXTRA_STATS = {
    "defensive": {"kicksBlocked"},
    "scoring": {"returnTouchdowns", "fieldGoals", "kickExtraPoints"},
}

API_URL = (
    "https://sports.core.api.espn.com/v2/sports/football/leagues/"
    "college-football/seasons/{season}/types/2/teams/{team_id}/statistics"
)


def fetch_one(season: int, team_id: str, retries: int = 3):
    url = API_URL.format(season=season, team_id=team_id)
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            out = {}
            for cat in raw.get("splits", {}).get("categories", []):
                cname = cat.get("name")
                if cname in KEEP_CATEGORIES:
                    out[cname] = {
                        s["name"]: s.get("value")
                        for s in cat.get("stats", [])
                        if "name" in s and "value" in s
                    }
                elif cname in EXTRA_STATS:
                    want = EXTRA_STATS[cname]
                    out[cname] = {
                        s["name"]: s.get("value")
                        for s in cat.get("stats", [])
                        if s.get("name") in want and "value" in s
                    }
            return f"{season}:{team_id}", out, None
        except urllib.error.HTTPError as e:
            last_err = f"HTTP {e.code}"
            if e.code == 404:
                return f"{season}:{team_id}", None, last_err
            time.sleep(0.5 * (attempt + 1))
        except Exception as e:
            last_err = str(e)
            time.sleep(0.5 * (attempt + 1))
    return f"{season}:{team_id}", None, last_err


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh", action="store_true", help="Re-fetch cached entries")
    parser.add_argument("--workers", type=int, default=16)
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    cache = {}
    if CACHE_FILE.exists() and not args.refresh:
        cache = json.loads(CACHE_FILE.read_text())

    hist = json.loads((ROOT / "src/data/history.json").read_text())
    pairs = set()
    for g in hist:
        pairs.add((int(g["season"]), str(g["home"]["id"])))
        pairs.add((int(g["season"]), str(g["away"]["id"])))

    seed = json.loads((ROOT / "src/data/seed.json").read_text())
    for tid in seed["teams"].keys():
        pairs.add((2026, str(tid)))

    todo = sorted(p for p in pairs if f"{p[0]}:{p[1]}" not in cache)
    print(f"Total unique (season, team_id) pairs: {len(pairs)} | Cached: {len(cache)} | To fetch: {len(todo)}")

    errors = []
    if todo:
        t0 = time.time()
        done = 0
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = [ex.submit(fetch_one, s, tid) for s, tid in todo]
            for fut in concurrent.futures.as_completed(futs):
                key, data, err = fut.result()
                done += 1
                if err is not None or data is None:
                    errors.append((key, err))
                else:
                    cache[key] = data
                if done % 100 == 0 or done == len(todo):
                    print(f"  Fetched {done}/{len(todo)} ({time.time() - t0:.1f}s) | errors={len(errors)}", flush=True)

        # Write deterministically sorted JSON
        sorted_cache = {k: cache[k] for k in sorted(cache.keys())}
        CACHE_FILE.write_text(json.dumps(sorted_cache, indent=1, sort_keys=True) + "\n")

    print(f"Saved {len(cache)} records to {CACHE_FILE} ({CACHE_FILE.stat().st_size / 1024:.1f} KB)")
    if errors:
        print(f"Errors ({len(errors)}):")
        for k, e in errors[:20]:
            print(f"  {k}: {e}")
        sys.exit(0)


if __name__ == "__main__":
    main()
