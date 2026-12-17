#!/usr/bin/env python3
"""Fetch and cache two supplementary Wikipedia datasets (polite batch queries):
1. Section-0 wikitext of 2014-2020 newly hired FBS head coaches, to identify
   coordinators poached from bowl teams (matching Wikipedia's 2021-2026
   'Previous position' column).
2. Section-0 wikitext of '<year> <team> football team' pages for bowl teams
   with a pre-bowl head coaching change, to verify whether an interim/new HC
   coached the bowl vs a lame-duck HC stayed to coach the bowl.
"""
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
REPO = ROOT.parent.parent
UA = "CFPOracleResearchBot/1.0 (https://github.com/ramiz-bozai/cfp-oracle)"

ALIASES = {
    "app state": "appalachian state",
    "uconn": "connecticut",
    "fiu": "florida international",
    "florida intl": "florida international",
    "hawaii": "hawaii",
    "hawai'i": "hawaii",
    "miami (fl)": "miami",
    "southern mississippi": "southern miss",
    "louisiana-monroe": "louisiana-monroe",
    "ulm": "louisiana-monroe",
    "ul monroe": "louisiana-monroe",
    "pitt": "pittsburgh",
    "umass": "massachusetts",
    "mississippi": "ole miss",
    "louisiana-lafayette": "louisiana",
    "ul lafayette": "louisiana",
    "sam houston state": "sam houston",
    "fau": "florida atlantic",
    "wku": "western kentucky",
    "central florida": "ucf",
    "usf": "south florida",
    "north carolina state": "nc state",
}


def norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower().strip()
    s = s.replace("\u2013", "-").replace("\u2014", "-")
    return ALIASES.get(s, s)


def fetch_json(url: str) -> dict:
    for attempt in range(4):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = 6 * (attempt + 1)
                print(f"  429, sleeping {wait}s...")
                time.sleep(wait)
            else:
                raise
    raise RuntimeError(f"Failed {url}")


def batch_fetch_section0(titles: list[str], batch_size: int = 35) -> dict[str, dict]:
    """Return mapping from requested title -> {resolved_title, wikitext}."""
    results = {}
    unique = list(dict.fromkeys(titles))
    for i in range(0, len(unique), batch_size):
        batch = unique[i : i + batch_size]
        url = (
            "https://en.wikipedia.org/w/api.php?action=query&prop=revisions"
            "&rvprop=content&rvsection=0&redirects=1&format=json&titles="
            + urllib.parse.quote("|".join(batch))
        )
        data = fetch_json(url)
        norm_map = {n["from"]: n["to"] for n in data.get("query", {}).get("normalized", [])}
        redir_map = {r["from"]: r["to"] for r in data.get("query", {}).get("redirects", [])}
        pages = data.get("query", {}).get("pages", {})
        by_title = {}
        for pid, p in pages.items():
            if "revisions" in p:
                by_title[p["title"]] = p["revisions"][0]["*"]
        for orig in batch:
            t = norm_map.get(orig, orig)
            t = redir_map.get(t, t)
            if t in by_title:
                results[orig] = {"resolved_title": t, "wikitext": by_title[t]}
            else:
                results[orig] = {"resolved_title": None, "wikitext": ""}
        print(f"  batch {i // batch_size + 1}/{(len(unique) - 1) // batch_size + 1}: fetched {len(batch)} titles")
        time.sleep(1.5)
    return results


def extract_coach_wiki_links() -> dict[str, str]:
    """Extract display_name -> wiki_page_title from 2014-2020 coaching changes wikitext."""
    mapping = {}
    for yr in range(2014, 2021):
        wt = (DATA / "wiki_seasons" / f"{yr}_coaching_changes.wikitext").read_text()
        # [[Target|Display]]
        for target, disp in re.findall(r"\[\[([^|\]]+)\|([^\]]+)\]\]", wt):
            mapping[disp.strip()] = target.strip()
        # [[Target]]
        for target in re.findall(r"\[\[([^|\]]+)\]\]", wt):
            mapping.setdefault(target.strip(), target.strip())
        # {{sortname|First|Last|link|...}}
        for m in re.finditer(r"\{\{sortname\|([^}]+)\}\}", wt, flags=re.I):
            parts = [p.strip() for p in m.group(1).split("|")]
            pos = [p for p in parts if "=" not in p]
            if len(pos) >= 2:
                disp = f"{pos[0]} {pos[1]}"
                link = pos[2] if len(pos) >= 3 and pos[2] else disp
                mapping[disp] = link
    return mapping


def fetch_coach_infoboxes():
    out_file = DATA / "coach_infoboxes_2014_2020.json"
    if out_file.exists():
        print(f"Cached: {out_file}")
        return
    recs = json.loads((DATA / "wiki_coaching_changes.json").read_text())
    link_map = extract_coach_wiki_links()
    titles = []
    coach_to_title = {}
    for r in recs:
        if r["season"] <= 2020 and r["replacement"]:
            rep = r["replacement"]
            if "interim" in rep.lower():
                continue
            rep_clean = re.sub(r"\s*\([^)]*\)", "", rep).strip()
            if not rep_clean or rep_clean.lower() in ("none", "tbd", "n/a"):
                continue
            wiki_title = link_map.get(rep_clean, rep_clean)
            coach_to_title[rep_clean] = wiki_title
            titles.append(wiki_title)

    print(f"Fetching {len(set(titles))} 2014-2020 coach infoboxes...")
    fetched = batch_fetch_section0(titles)
    out = {
        coach: {
            "requested_title": title,
            "resolved_title": fetched[title]["resolved_title"],
            "wikitext": fetched[title]["wikitext"],
        }
        for coach, title in coach_to_title.items()
    }
    out_file.write_text(json.dumps(out, indent=2) + "\n")
    found = sum(1 for v in out.values() if v["wikitext"])
    print(f"Saved {found}/{len(out)} coach infoboxes -> {out_file}")


def fetch_team_season_infoboxes():
    out_file = DATA / "team_season_infoboxes.json"
    if out_file.exists():
        print(f"Cached: {out_file}")
        return
    history = json.loads((REPO / "src/data/history.json").read_text())
    recs = json.loads((DATA / "wiki_coaching_changes.json").read_text())

    # Build (season, norm(school)) -> wiki link from wikitext for football team
    # Easier: search Wikipedia title "<season> <team> football team" via opensearch or redirect from "<season> <Team> football team"
    # Wait: Wikipedia's season pages link directly to [[<School> <Mascot> football|<School>]]!
    school_to_football = {}
    for yr in range(2014, 2027):
        wt = (DATA / "wiki_seasons" / f"{yr}_coaching_changes.wikitext").read_text()
        for target, disp in re.findall(r"\[\[([^|\]]+football[^|\]]*)\|([^\]]+)\]\]", wt, flags=re.I):
            # Strip leading year if present like "2016 Baylor Bears football team"
            t = re.sub(r"^\d{4}\s+", "", target.strip())
            t = re.sub(r"\s+team$", "", t, flags=re.I).strip()
            school_to_football[norm(disp.strip())] = t

    by_st = {}
    for r in recs:
        by_st.setdefault((r["season"], norm(r["school"])), []).append(r)

    queries = {}
    for g in history:
        gdate = g["date"][:10]
        for side in ("home", "away"):
            t = g[side]
            key = (g["season"], norm(t["name"]))
            rs = [r for r in by_st.get(key, []) if r["date"] and r["date"] <= gdate]
            if rs:
                fb = school_to_football.get(key[1])
                if fb:
                    queries[f"{g['season']}|{key[1]}"] = f"{g['season']} {fb} team"

    print(f"Fetching {len(queries)} team-season infoboxes...")
    fetched = batch_fetch_section0(list(queries.values()))
    out = {
        k: {
            "requested_title": title,
            "resolved_title": fetched[title]["resolved_title"],
            "wikitext": fetched[title]["wikitext"],
        }
        for k, title in queries.items()
    }
    out_file.write_text(json.dumps(out, indent=2) + "\n")
    found = sum(1 for v in out.values() if v["wikitext"])
    print(f"Saved {found}/{len(out)} team-season infoboxes -> {out_file}")


if __name__ == "__main__":
    fetch_coach_infoboxes()
    fetch_team_season_infoboxes()
