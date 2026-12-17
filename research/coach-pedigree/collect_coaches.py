#!/usr/bin/env python3
"""Fetch Wikipedia articles for all head coaches in matched_games.json (and 2026-27 CFP coaches)
and parse their complete career FBS bowl/postseason records by season.

Caches raw coach wikitext in research/coach-pedigree/data/wiki_coaches_raw.json
and parsed career bowl histories in research/coach-pedigree/data/coach_histories.json.
"""
import json
import re
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"
UA = {"User-Agent": "cfp-oracle-research/1.0 (https://github.com/ramiz-bozai/cfp-oracle)"}

# Extra 2026-27 bracket coaches to ensure they are included in cache
EXTRA_COACHES = [
    "Kirby Smart",
    "Morgan Scalley",
    "Marcus Freeman",
    "Jake Dickert",
    "Justin Kramer",
    "Steve Sarkisian",
    "Josh Heupel",
    "Mario Cristobal",
    "Kalani Sitake",
    "Curt Cignetti",
    "Joey McGuire",
    "Kirk Ferentz",
    "Spencer Danielson",
]


def wiki_fetch_batch_with_redirects(titles):
    """Fetch wikitext for titles and return (pages_by_canon_title, redirect_map)."""
    pages_out = {}
    redir_map = {}
    norm_map = {}
    for i in range(0, len(titles), 50):
        batch = titles[i : i + 50]
        url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
            {
                "action": "query",
                "titles": "|".join(batch),
                "prop": "revisions",
                "rvprop": "content",
                "rvslots": "main",
                "format": "json",
                "redirects": 1,
            }
        )
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.loads(r.read())
        q = d.get("query", {})
        for n in q.get("normalized", []):
            norm_map[n["from"]] = n["to"]
        for r_item in q.get("redirects", []):
            redir_map[r_item["from"]] = r_item["to"]
        for p in q.get("pages", {}).values():
            if "revisions" in p:
                pages_out[p["title"]] = p["revisions"][0]["slots"]["main"]["*"]
        time.sleep(0.15)
    # Build complete resolution map
    full_map = {}
    for t in titles:
        cur = norm_map.get(t, t)
        seen = set()
        while cur in redir_map and cur not in seen:
            seen.add(cur)
            cur = redir_map[cur]
        full_map[t] = cur
    return pages_out, full_map


def extract_templates(wt, name_regex):
    """Extract all {{<name_regex> ...}} blocks with their start positions."""
    out = []
    for m in re.finditer(r"\{\{\s*(?:" + name_regex + r")\b", wt, re.IGNORECASE):
        start = m.start()
        depth = 0
        pos = start
        while pos < len(wt):
            if wt[pos : pos + 2] == "{{":
                depth += 1
                pos += 2
            elif wt[pos : pos + 2] == "}}":
                depth -= 1
                pos += 2
                if depth == 0:
                    out.append((start, wt[start:pos]))
                    break
            else:
                pos += 1
    return out


def parse_template_fields(tpl):
    inner = tpl[2:-2]
    fields = {}
    depth_b = 0
    depth_k = 0
    parts = []
    cur = []
    i = 0
    while i < len(inner):
        c2 = inner[i : i + 2]
        if c2 == "{{":
            depth_b += 1
            cur.append(c2)
            i += 2
        elif c2 == "}}":
            depth_b = max(0, depth_b - 1)
            cur.append(c2)
            i += 2
        elif c2 == "[[":
            depth_k += 1
            cur.append(c2)
            i += 2
        elif c2 == "]]":
            depth_k = max(0, depth_k - 1)
            cur.append(c2)
            i += 2
        elif inner[i] == "|" and depth_b == 0 and depth_k == 0:
            parts.append("".join(cur))
            cur = []
            i += 1
        else:
            cur.append(inner[i])
            i += 1
    if cur:
        parts.append("".join(cur))
    header = parts[0].strip().lower()
    for part in parts[1:]:
        if "=" in part:
            k, v = part.split("=", 1)
            fields[k.strip().lower()] = v.strip()
    return header, fields


NON_FBS_PATTERNS = re.compile(
    r"(?:division\s*(?:i-aa|fcs|ii|iii)|fcs\b|i-aa\b|naia\b|njcaa\b|juco\b|"
    r"d-?ii\b|d-?iii\b|ncaa\s+div\.?\s*(?:ii|iii|i-aa|fcs)|"
    r"celebration\s+bowl|heritage\s+bowl|pioneer\s+bowl|mineral\s+water\s+bowl|"
    r"ncaa\s+division\s+(?:i\s+fcs|i-aa|ii|iii)|"
    r"playoff\s+(?:first|second|quarterfinal|semifinal|championship)\s+round|"
    r"first\s+round|second\s+round|quarterfinal|semifinal|championship\s+game)",
    re.IGNORECASE,
)

# Wait: CFP uses First Round, Quarterfinal, Semifinal, Championship! So we must allow CFP/FBS!
FBS_YEAR_PATTERNS = re.compile(
    r"(?:division\s+i\s+fbs|division\s+i-a\b|ncaa\s+university\s+division|"
    r"college\s+football\s+playoff|cfp\b|bcs\b)",
    re.IGNORECASE,
)

NON_FBS_SUBHEAD = re.compile(
    r"(?:division\s*(?:i-aa|fcs|ii|iii)|fcs\b|i-aa\b|naia\b|njcaa\b|"
    r"missouri\s+valley\s+football|big\s+sky|colonial\s+athletic|caa\s+football|"
    r"southern\s+conference|southland|ohio\s+valley|meac|swac|patriot\s+league|"
    r"ivy\s+league|northeast\s+conference|pioneer\s+football|big\s+south|"
    r"great\s+lakes\s+intercollegiate|gliac|psac|nsic|miac|wiac|rmac|lsc|"
    r"gulf\s+south|south\s+atlantic\s+conference|ciAA|siac|great\s+american|"
    r"heartland|american\s+southwest|scac|uac|asun|western\s+football|"
    r"ncaa\s+division\s+ii|ncaa\s+division\s+iii|college\s+division)",
    re.IGNORECASE,
)


def strip_refs_and_notes(s):
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", s, flags=re.DOTALL | re.IGNORECASE)
    s = re.sub(r"<ref[^>]*/>", "", s, flags=re.IGNORECASE)
    s = re.sub(r"<!--.*?-->", "", s, flags=re.DOTALL)
    s = re.sub(r"\{\{efn\|.*?\}\}", "", s, flags=re.DOTALL | re.IGNORECASE)
    return s


def parse_bowl_outcomes(raw_outcome, raw_bowlname):
    """Parse W/L/T outcomes from bowloutcome + multi-game CFP entries embedded in bowlname."""
    tokens = []
    if raw_outcome:
        s = strip_refs_and_notes(raw_outcome)
        s = re.sub(r"<sup[^>]*>.*?</sup>", "", s, flags=re.DOTALL | re.IGNORECASE)
        s = re.sub(r"<[^>]+>", " ", s)
        s = re.sub(r"'''?", "", s)
        s = re.sub(r"\{\{[^}]+\}\}", "", s)
        s = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", s)
        s = re.sub(r"\[\[([^\]]+)\]\]", r"\1", s)
        if re.search(r"\b(cancel|no\s+contest|postpone|tbd|pending|did\s+not\s+coach|opt)\b", s, re.I):
            return []
        tokens = re.findall(r"\b([WLT])\b", s)

    # Multi-game CFP seasons embed 2nd/3rd/4th (or ALL, when bowloutcome is blank) outcomes inside bowlname
    bn = strip_refs_and_notes(raw_bowlname)
    extra = re.findall(r"'''\s*([WL])\s*'''", bn)
    if not extra:
        extra = re.findall(r"(?:^|<br\s*/?>|,)\s*([WL])\s+\[\[", bn, flags=re.IGNORECASE)
    tokens.extend(e.upper() for e in extra)
    return tokens


def parse_coach_fbs_bowls(wt):
    """Parse all FBS bowl/CFP appearances by season from a coach's Wikipedia wikitext.

    Returns dict: {season_int: [{"bowl": str, "outcome": "W"|"L"|"T"}, ...]}
    """
    blocks = extract_templates(wt, r"CFB Yearly Record Subhead|CFB Yearly Record Entry")
    if not blocks:
        return {}

    bowls_by_season = defaultdict(list)
    subhead_is_non_fbs = False

    for _, tpl in blocks:
        header, fields = parse_template_fields(tpl)
        if "subhead" in header:
            conf_raw = fields.get("conf", "") + " " + fields.get("name", "")
            subhead_is_non_fbs = bool(NON_FBS_SUBHEAD.search(conf_raw))
            continue

        # Entry
        year_raw = fields.get("year", "")
        bowlname_raw = strip_refs_and_notes(fields.get("bowlname", "")).strip()
        outcome_raw = fields.get("bowloutcome", "").strip()
        if not bowlname_raw:
            continue

        m_y = re.search(r"\b(19\d\d|20\d\d)\b", year_raw)
        if not m_y:
            continue
        season = int(m_y.group(1))

        # Determine if this entry is FBS
        # Explicit FBS marker in year link overrides subhead
        if FBS_YEAR_PATTERNS.search(year_raw):
            is_fbs = True
        elif re.search(r"(?:division\s+i\s+fcs|division\s+i-aa|division\s+ii|division\s+iii|naia|njcaa)", year_raw, re.I):
            is_fbs = False
        elif subhead_is_non_fbs:
            is_fbs = False
        else:
            # Check bowlname itself for lower-division playoff terms
            if re.search(r"(?:division\s+(?:i\s+fcs|i-aa|ii|iii)|fcs\s+playoff|naia\s+|celebration\s+bowl|heritage\s+bowl|mineral\s+water)", bowlname_raw, re.I):
                is_fbs = False
            else:
                is_fbs = True

        if not is_fbs:
            continue

        # Skip cancelled bowls in bowlname
        if re.search(r"\b(cancel|no\s+contest|did\s+not\s+coach)\b", bowlname_raw, re.I):
            continue

        outcomes = parse_bowl_outcomes(outcome_raw, bowlname_raw)
        clean_bowl = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", bowlname_raw)
        clean_bowl = re.sub(r"\[\[([^\]]+)\]\]", r"\1", clean_bowl)
        clean_bowl = re.sub(r"<[^>]+>", " ", clean_bowl)
        clean_bowl = re.sub(r"\s+", " ", clean_bowl).strip()

        for o in outcomes:
            bowls_by_season[season].append({"bowl": clean_bowl, "outcome": o})

    return dict(bowls_by_season)


def main():
    matched = json.loads((DATA_DIR / "matched_games.json").read_text())
    history = {g["id"]: g for g in json.loads((ROOT / "src/data/history.json").read_text())}

    # Collect unique coach wiki titles (or fallback to name)
    raw_titles = set(EXTRA_COACHES)
    missing_wiki = []
    for gid, m in matched.items():
        for side in ("home_coach", "away_coach"):
            c = m[side]
            if c["wiki"]:
                raw_titles.add(c["wiki"])
            else:
                missing_wiki.append((gid, m["season"], side, c["name"]))
                if c["name"]:
                    raw_titles.add(c["name"])

    print(f"Unique coach titles to fetch: {len(raw_titles)} (missing wiki link: {len(missing_wiki)})")
    if missing_wiki:
        print("  Missing wiki sample:", missing_wiki[:10])

    raw_cache = DATA_DIR / "wiki_coaches_raw.json"
    map_cache = DATA_DIR / "coach_redirect_map.json"
    if raw_cache.exists() and map_cache.exists():
        coaches_raw = json.loads(raw_cache.read_text())
        redir_map = json.loads(map_cache.read_text())
        # Fetch any newly added titles
        needed = [t for t in sorted(raw_titles) if t not in redir_map]
        if needed:
            print(f"Fetching {len(needed)} additional coach pages...")
            p2, m2 = wiki_fetch_batch_with_redirects(needed)
            coaches_raw.update(p2)
            redir_map.update(m2)
            raw_cache.write_text(json.dumps(coaches_raw, indent=1))
            map_cache.write_text(json.dumps(redir_map, indent=1))
        print(f"Loaded {len(coaches_raw)} cached coach pages.")
    else:
        print("Fetching coach pages from Wikipedia...")
        coaches_raw, redir_map = wiki_fetch_batch_with_redirects(sorted(raw_titles))
        raw_cache.write_text(json.dumps(coaches_raw, indent=1))
        map_cache.write_text(json.dumps(redir_map, indent=1))
        print(f"Cached {len(coaches_raw)} coach pages.")

    # Parse every coach's FBS bowl history
    histories = {}
    no_page = []
    no_table = []
    for raw_t in sorted(raw_titles):
        canon = redir_map.get(raw_t, raw_t)
        if canon in histories:
            continue
        wt = coaches_raw.get(canon)
        if not wt:
            no_page.append((raw_t, canon))
            histories[canon] = {}
            continue
        b = parse_coach_fbs_bowls(wt)
        if not b:
            no_table.append(canon)
        histories[canon] = b

    print(f"Parsed {len(histories)} unique canonical coaches.")
    print(f"  No Wikipedia page found: {len(no_page)} -> {no_page[:10]}")
    print(f"  No FBS bowl entries parsed (often 1st-time/interim coaches): {len(no_table)}")

    # Cross-validate 2014-2025 bowl counts against matched_games.json!
    # Count how many games in history.json each coach coached in seasons 2014-2025
    hist_wl = defaultdict(lambda: [0, 0])
    for gid, m in matched.items():
        g = history[gid]
        hs, as_ = g["home"]["score"], g["away"]["score"]
        if hs == as_:
            continue
        hc_canon = redir_map.get(m["home_coach"]["wiki"] or m["home_coach"]["name"], m["home_coach"]["name"])
        ac_canon = redir_map.get(m["away_coach"]["wiki"] or m["away_coach"]["name"], m["away_coach"]["name"])
        if hs > as_:
            hist_wl[hc_canon][0] += 1
            hist_wl[ac_canon][1] += 1
        else:
            hist_wl[hc_canon][1] += 1
            hist_wl[ac_canon][0] += 1

    mismatches = []
    for canon, (hw, hl) in sorted(hist_wl.items()):
        wiki_b = histories.get(canon, {})
        ww = sum(1 for s, lst in wiki_b.items() if 2014 <= s <= 2025 for x in lst if x["outcome"] == "W")
        wl = sum(1 for s, lst in wiki_b.items() if 2014 <= s <= 2025 for x in lst if x["outcome"] == "L")
        if abs((ww + wl) - (hw + hl)) >= 2 or (ww != hw and wl != hl):
            mismatches.append((canon, f"hist={hw}-{hl}", f"wiki_14_25={ww}-{wl}"))

    print(f"\nCross-validation (2014-2025): {len(mismatches)} coaches with >=2 game diff or both W&L diff:")
    for mm in mismatches[:30]:
        print(" ", mm)

    (DATA_DIR / "coach_histories.json").write_text(json.dumps(histories, indent=1))


if __name__ == "__main__":
    main()
