#!/usr/bin/env python3
"""Collect and cache raw public data for the draft-talent lens.

Data sources:
1. nflverse draft_picks.csv (1980-2026 NFL Drafts, sourced from Pro-Football-Reference)
   https://github.com/nflverse/nflverse-data/releases/download/draft_picks/draft_picks.csv
2. ESPN CFB Game Summary API (boxscore participants for all 487 bowl/playoff games in history.json)
   https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event=<id>
3. Tankathon 2027 NFL Draft Big Board (consensus projected 2027 draft ranks for current 2026-27 bracket)
   https://www.tankathon.com/nfl/big_board
"""
import concurrent.futures
import html
import json
import re
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

NFLVERSE_URL = "https://github.com/nflverse/nflverse-data/releases/download/draft_picks/draft_picks.csv"
TANKATHON_URL = "https://www.tankathon.com/nfl/big_board"
ESPN_SUMMARY_URL = "https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event={event_id}"

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def fetch_bytes(url: str, timeout: int = 20, retries: int = 3) -> bytes:
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as e:
            last_err = e
            time.sleep(0.5 * (attempt + 1))
    raise last_err


def collect_nflverse():
    out = DATA_DIR / "nflverse_draft_picks.csv"
    if out.exists() and out.stat().st_size > 100_000:
        print(f"[nflverse] cached: {out} ({out.stat().st_size:,} bytes)")
        return
    raw = fetch_bytes(NFLVERSE_URL, timeout=30)
    out.write_bytes(raw)
    print(f"[nflverse] downloaded: {out} ({len(raw):,} bytes)")


def fetch_bowl_participants(event_id: str) -> tuple[str, dict]:
    raw = fetch_bytes(ESPN_SUMMARY_URL.format(event_id=event_id), timeout=20, retries=3)
    data = json.loads(raw)
    teams_out = {}
    players_block = data.get("boxscore", {}).get("players", [])
    for tb in players_block:
        tid = str(tb.get("team", {}).get("id", ""))
        names = set()
        cats = set()
        for sg in tb.get("statistics", []):
            cname = sg.get("name", "")
            aths = sg.get("athletes", [])
            if cname and aths:
                cats.add(cname)
            for a in aths:
                ath = a.get("athlete", {})
                dn = ath.get("displayName") or ath.get("fullName")
                if dn:
                    names.add(dn)
        if tid:
            teams_out[tid] = {
                "players": sorted(names),
                "has_defensive": "defensive" in cats,
            }
    return event_id, teams_out


def collect_bowl_participants():
    out = DATA_DIR / "bowl_participants.json"
    history = json.loads((ROOT / "src/data/history.json").read_text())
    existing = json.loads(out.read_text()) if out.exists() else {}
    def _valid(entry):
        if not entry:
            return False
        first = next(iter(entry.values()))
        return isinstance(first, dict) and "has_defensive" in first
    todo = [g["id"] for g in history if not _valid(existing.get(g["id"]))]
    if not todo:
        print(f"[espn] cached all {len(existing)} games in {out}")
        return

    print(f"[espn] fetching boxscore participants for {len(todo)}/{len(history)} games...")
    errors = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
        futs = {ex.submit(fetch_bowl_participants, eid): eid for eid in todo}
        done = 0
        for fut in concurrent.futures.as_completed(futs):
            eid = futs[fut]
            try:
                _, res = fut.result()
                existing[eid] = res
            except Exception as e:
                errors.append((eid, str(e)))
            done += 1
            if done % 100 == 0 or done == len(todo):
                print(f"[espn] progress: {done}/{len(todo)} (errors={len(errors)})")

    out.write_text(json.dumps(existing, indent=2, sort_keys=True) + "\n")
    print(f"[espn] saved {len(existing)} games to {out}; errors={len(errors)}")
    if errors:
        print("Sample errors:", errors[:5])


def collect_tankathon():
    out = DATA_DIR / "tankathon_2027_big_board.json"
    if out.exists() and out.stat().st_size > 5_000:
        existing = json.loads(out.read_text())
        if existing and [p["rank"] for p in existing] == list(range(1, len(existing) + 1)):
            print(f"[tankathon] cached: {out} ({len(existing)} prospects)")
            return
    raw_html = fetch_bytes(TANKATHON_URL, timeout=25).decode("utf-8", "ignore")
    # Extract rank, name, position, school from Tankathon main Overall Big Board (stop at first rank reset)
    blocks = re.findall(
        r'class="mock-row-pick-number"[^>]*>\s*(\d+)\s*</div>.*?'
        r'class="mock-row-name"[^>]*>(.*?)</div>.*?'
        r'class="mock-row-school-position"[^>]*>(.*?)</div>',
        raw_html,
        re.S,
    )
    prospects = []
    for rank_s, name_raw, sp_raw in blocks:
        rank = int(rank_s)
        if prospects and rank <= prospects[-1]["rank"]:
            break
        name = html.unescape(re.sub(r"<[^>]+>", "", name_raw)).strip()
        sp = html.unescape(re.sub(r"<[^>]+>", "", sp_raw)).strip()
        parts = [p.strip() for p in sp.split("|")]
        pos = parts[0] if len(parts) > 0 else ""
        school = parts[1] if len(parts) > 1 else ""
        prospects.append({
            "rank": rank,
            "name": name,
            "position": pos,
            "school": school,
        })
    out.write_text(json.dumps(prospects, indent=2) + "\n")
    print(f"[tankathon] parsed {len(prospects)} prospects (ranks 1..{prospects[-1]['rank']}) -> {out}")


if __name__ == "__main__":
    collect_nflverse()
    collect_bowl_participants()
    collect_tankathon()
