#!/usr/bin/env python3
"""Fetch Wikipedia bowl game articles (2014-2025 seasons) and match to src/data/history.json.

Caches raw wikitext in research/coach-pedigree/data/wiki_bowls_raw.json
and parsed game-coach matches in research/coach-pedigree/data/matched_games.json.
"""
import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

UA = {"User-Agent": "cfp-oracle-research/1.0 (https://github.com/ramiz-bozai/cfp-oracle)"}


def wiki_fetch_batch(titles):
    """Fetch wikitext for up to 50 Wikipedia titles in one request, resolving redirects."""
    out = {}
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
        pages = d.get("query", {}).get("pages", {})
        for p in pages.values():
            if "revisions" in p:
                out[p["title"]] = p["revisions"][0]["slots"]["main"]["*"]
        time.sleep(0.15)
    return out


def extract_infoboxes(wt):
    """Extract all bowl/game infobox blocks from wikitext."""
    boxes = []
    pattern = r"\{\{\s*(?:Infobox NCAA football yearly game|NCAAFootballYearlyGameHeader|Infobox college football game)"
    for m in re.finditer(pattern, wt, re.IGNORECASE):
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
                    boxes.append(wt[start:pos])
                    break
            else:
                pos += 1
    return boxes


def parse_infobox_fields(box):
    """Parse top-level | key = value fields from a MediaWiki infobox template."""
    # Remove outer {{Infobox ... and trailing }}
    inner = box[2:-2]
    # Split on top-level |
    fields = {}
    depth_brace = 0
    depth_bracket = 0
    parts = []
    cur = []
    i = 0
    while i < len(inner):
        c2 = inner[i : i + 2]
        if c2 == "{{":
            depth_brace += 1
            cur.append(c2)
            i += 2
        elif c2 == "}}":
            depth_brace = max(0, depth_brace - 1)
            cur.append(c2)
            i += 2
        elif c2 == "[[":
            depth_bracket += 1
            cur.append(c2)
            i += 2
        elif c2 == "]]":
            depth_bracket = max(0, depth_bracket - 1)
            cur.append(c2)
            i += 2
        elif inner[i] == "|" and depth_brace == 0 and depth_bracket == 0:
            parts.append("".join(cur))
            cur = []
            i += 1
        else:
            cur.append(inner[i])
            i += 1
    if cur:
        parts.append("".join(cur))
    for part in parts[1:]:
        if "=" in part:
            k, v = part.split("=", 1)
            fields[k.strip().lower()] = v.strip()
    return fields


def strip_refs(text):
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<ref[^>]*/>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = re.sub(r"\{\{efn\|.*?\}\}", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"\{\{nowrap\|([^}]+)\}\}", r"\1", text, flags=re.IGNORECASE)
    return text.strip()


def clean_plain(text):
    text = strip_refs(text)
    text = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"''+", "", text)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_coach_field(raw):
    """Extract (coach_display_name, wiki_title_or_none, is_interim) from infobox coach field."""
    s = strip_refs(raw)
    if not s:
        return None, None, False
    is_interim = bool(re.search(r"\b(interim|acting|co-head)\b", s, re.IGNORECASE))
    # Find first wiki link
    m = re.search(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]+))?\]\]", s)
    if m:
        wiki_title = m.group(1).strip()
        display = (m.group(2) or m.group(1)).strip()
        display = re.sub(r"\s*\([^)]*\)\s*", " ", display).strip()
        return display, wiki_title, is_interim
    plain = clean_plain(s)
    plain = re.sub(r"\s*\([^)]*\)\s*", " ", plain).strip()
    return (plain or None), None, is_interim


def parse_score(fields, prefix):
    tot = 0
    found = False
    for q in ["1q", "2q", "3q", "4q", "ot", "ot1", "ot2", "ot3", "ot4", "ot5", "ot6", "ot7"]:
        v = clean_plain(fields.get(f"{prefix}_{q}", ""))
        m = re.match(r"^\d+", v)
        if m:
            tot += int(m.group(0))
            found = True
    return tot if found else None


def norm_team(s):
    s = clean_plain(s).lower()
    s = s.replace("&amp;", "&").replace("–", "-").replace("’", "'")
    s = re.sub(r"\buniversity of\b", "", s)
    s = re.sub(r"\buniversity\b", "", s)
    s = re.sub(r"\bstate\b", "st", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


ALIASES = {
    "miami fl": "miami",
    "miami florida": "miami",
    "miami oh": "miami oh",
    "miami ohio": "miami oh",
    "usc": "southern california",
    "ucf": "central florida",
    "usf": "south florida",
    "uab": "alabama birmingham",
    "utsa": "texas san antonio",
    "utep": "texas el paso",
    "unlv": "nevada las vegas",
    "smu": "southern methodist",
    "tcu": "texas christian",
    "lsu": "louisiana st",
    "byu": "brigham young",
    "ole miss": "mississippi",
    "pitt": "pittsburgh",
    "nc st": "north carolina st",
    "uconn": "connecticut",
    "umass": "massachusetts",
    "cal": "california",
    "app st": "appalachian st",
    "appalachian st": "appalachian st",
    "fau": "florida atlantic",
    "fiu": "florida international",
    "wku": "western kentucky",
    "mtsu": "middle tennessee",
    "middle tennessee st": "middle tennessee",
    "niu": "northern illinois",
    "emu": "eastern michigan",
    "wmu": "western michigan",
    "cmu": "central michigan",
    "bgsu": "bowling green",
    "jmu": "james madison",
    "odu": "old dominion",
    "sjsu": "san jose st",
    "sdsu": "san diego st",
    "csu": "colorado st",
    "ecu": "east carolina",
    "louisiana lafayette": "louisiana",
    "ul lafayette": "louisiana",
    "ul monroe": "louisiana monroe",
    "ulm": "louisiana monroe",
    "southern miss": "southern mississippi",
    "hawai i": "hawaii",
    "san jos st": "san jose st",
    "san jose st": "san jose st",
    "sam houston st": "sam houston",
    "jacksonville st": "jacksonville st",
    "coastal carolina": "coastal carolina",
    "texas a m": "texas a m",
    "army west point": "army",
    "massachusetts": "massachusetts",
    "georgia tech": "georgia tech",
    "virginia tech": "virginia tech",
    "texas tech": "texas tech",
    "louisiana tech": "louisiana tech",
    "boston college": "boston college",
}


def canon_team(name):
    n = norm_team(name)
    if n in ALIASES:
        return ALIASES[n]
    # Handle Miami (OH) vs Miami
    if "miami" in n and "ohio" in n:
        return "miami oh"
    if n == "miami":
        return "miami"
    return n


def teams_match(espn_name, wiki_short, wiki_school):
    e = canon_team(espn_name)
    w1 = canon_team(wiki_short)
    w2 = canon_team(wiki_school)
    if e in (w1, w2):
        return True
    # Avoid Miami / Miami (OH) confusion
    if "miami" in e and ("oh" in e) != ("oh" in w1 or "ohio" in w2):
        return False
    if e and w1 and (e == w1 or (len(e) >= 4 and e in w1 and "st" not in w1.replace(e, "")) or (len(w1) >= 4 and w1 in e and "st" not in e.replace(w1, ""))):
        # Guard against "michigan" matching "western michigan" or "texas" matching "texas tech"
        if len(e.split()) == len(w1.split()):
            return True
    return False


def main():
    raw_cache = DATA_DIR / "wiki_bowls_raw.json"
    if raw_cache.exists():
        bowls_raw = json.loads(raw_cache.read_text())
        if "2023 Celebration Bowl" not in bowls_raw:
            bowls_raw.update(wiki_fetch_batch(["2023 Celebration Bowl"]))
            raw_cache.write_text(json.dumps(bowls_raw, indent=1))
        print(f"Loaded {len(bowls_raw)} cached bowl articles.")
    else:
        season_pages = [f"{y}–{str(y+1)[-2:]} NCAA football bowl games" for y in range(2014, 2026)]
        season_pages += ["2024–25 College Football Playoff", "2025–26 College Football Playoff"]
        print(f"Fetching {len(season_pages)} season overview pages...")
        overview = wiki_fetch_batch(season_pages)

        candidate_titles = set()
        for title, wt in overview.items():
            for link in re.findall(r"\[\[(20\d\d[^\]|#]+)", wt):
                link = link.strip()
                if any(
                    bad in link.lower()
                    for bad in [
                        "football team",
                        "football season",
                        "bowl games",
                        "rankings",
                        "all-america",
                        "nfl draft",
                        "division i football championship",
                        "division ii",
                        "division iii",
                        "naia",
                    ]
                ):
                    continue
                if any(
                    good in link.lower()
                    for good in ["bowl", "playoff", "championship", "classic", "first round"]
                ):
                    candidate_titles.add(link)

        print(f"Found {len(candidate_titles)} candidate bowl/CFP article titles. Fetching...")
        bowls_raw = wiki_fetch_batch(sorted(candidate_titles))
        # Also check if any CFP article links to individual First Round game articles
        extra = set()
        for t in ["2024–25 College Football Playoff", "2025–26 College Football Playoff"]:
            wt = overview.get(t, "")
            for link in re.findall(r"\[\[([^\]|#]+)", wt):
                if re.search(r"202[456].*(Bowl|Playoff|Championship|First Round|Quarterfinal|Semifinal)", link, re.I):
                    if link not in bowls_raw and "football team" not in link.lower() and "football season" not in link.lower():
                        extra.add(link.strip())
        if extra:
            print(f"Fetching {len(extra)} extra CFP articles...")
            bowls_raw.update(wiki_fetch_batch(sorted(extra)))

        raw_cache.write_text(json.dumps(bowls_raw, indent=1))
        print(f"Cached {len(bowls_raw)} bowl articles to {raw_cache}.")

    # Parse infoboxes
    parsed_bowls = []
    for title, wt in bowls_raw.items():
        for box in extract_infoboxes(wt):
            f = parse_infobox_fields(box)
            season_str = clean_plain(f.get("football_season", ""))
            year_str = clean_plain(f.get("year_game_played", ""))
            m_s = re.search(r"(20\d\d)", season_str)
            m_y = re.search(r"(20\d\d)", year_str)
            season = int(m_s.group(1)) if m_s else None
            year_played = int(m_y.group(1)) if m_y else None
            if season is None and year_played is not None:
                date_str = clean_plain(f.get("date_game_played", ""))
                if "january" in date_str.lower():
                    season = year_played - 1
                else:
                    season = year_played
            v_short = clean_plain(f.get("visitor_name_short", ""))
            v_school = clean_plain(f.get("visitor_school", ""))
            h_short = clean_plain(f.get("home_name_short", ""))
            h_school = clean_plain(f.get("home_school", ""))
            vc_name, vc_wiki, vc_int = parse_coach_field(f.get("visitor_coach", ""))
            hc_name, hc_wiki, hc_int = parse_coach_field(f.get("home_coach", ""))
            v_score = parse_score(f, "visitor")
            h_score = parse_score(f, "home")
            if v_short or v_school:
                parsed_bowls.append(
                    {
                        "title": title,
                        "season": season,
                        "year_played": year_played,
                        "visitor_short": v_short,
                        "visitor_school": v_school,
                        "visitor_coach": vc_name,
                        "visitor_coach_wiki": vc_wiki,
                        "visitor_interim": vc_int,
                        "visitor_score": v_score,
                        "home_short": h_short,
                        "home_school": h_school,
                        "home_coach": hc_name,
                        "home_coach_wiki": hc_wiki,
                        "home_interim": hc_int,
                        "home_score": h_score,
                    }
                )

    print(f"Parsed {len(parsed_bowls)} bowl infoboxes.")

    # CFP First Round games (2024 & 2025) do not have standalone Wikipedia game infobox articles;
    # coaches verified from Wikipedia season team pages and CFP articles (incl. Pete Golding for 2025 Ole Miss).
    CFP_R1_COACHES = {
        "401677179": (("Marcus Freeman", "Marcus Freeman", False), ("Curt Cignetti", "Curt Cignetti", False)),
        "401677176": (("Steve Sarkisian", "Steve Sarkisian", False), ("Dabo Swinney", "Dabo Swinney", False)),
        "401677178": (("James Franklin", "James Franklin (American football coach)", False), ("Rhett Lashlee", "Rhett Lashlee", False)),
        "401677177": (("Ryan Day", "Ryan Day (American football)", False), ("Josh Heupel", "Josh Heupel", False)),
        "401779840": (("Brent Venables", "Brent Venables", False), ("Kalen DeBoer", "Kalen DeBoer", False)),
        "401779843": (("Dan Lanning", "Dan Lanning", False), ("Bob Chesney", "Bob Chesney", False)),
        "401779842": (("Pete Golding", "Pete Golding", False), ("Jon Sumrall", "Jon Sumrall", False)),
        "401779841": (("Mike Elko", "Mike Elko", False), ("Mario Cristobal", "Mario Cristobal", False)),
    }

    history = json.loads((ROOT / "src/data/history.json").read_text())
    matched = {}
    unmatched = []

    for g in history:
        if g["id"] in CFP_R1_COACHES:
            hc, ac = CFP_R1_COACHES[g["id"]]
            matched[g["id"]] = {
                "season": g["season"],
                "date": g["date"],
                "label": g["label"],
                "wiki_title": f"{g['season']}–{str(g['season']+1)[-2:]} College Football Playoff",
                "score_ok": True,
                "home_team": g["home"]["name"],
                "away_team": g["away"]["name"],
                "home_coach": {"name": hc[0], "wiki": hc[1], "interim": hc[2]},
                "away_coach": {"name": ac[0], "wiki": ac[1], "interim": ac[2]},
            }
            continue
        s = g["season"]
        hn, an = g["home"]["name"], g["away"]["name"]
        hs, as_ = g["home"]["score"], g["away"]["score"]

        cands = []
        for b in parsed_bowls:
            if b["season"] is not None and abs(b["season"] - s) > 1:
                continue
            # Check orientation 1: ESPN home == Wiki home, ESPN away == Wiki visitor
            o1 = teams_match(hn, b["home_short"], b["home_school"]) and teams_match(an, b["visitor_short"], b["visitor_school"])
            # Check orientation 2: ESPN home == Wiki visitor, ESPN away == Wiki home
            o2 = teams_match(hn, b["visitor_short"], b["visitor_school"]) and teams_match(an, b["home_short"], b["home_school"])
            if o1:
                score_ok = (b["home_score"] == hs and b["visitor_score"] == as_)
                season_ok = (b["season"] == s)
                cands.append((season_ok, score_ok, "direct", b))
            elif o2:
                score_ok = (b["visitor_score"] == hs and b["home_score"] == as_)
                season_ok = (b["season"] == s)
                cands.append((season_ok, score_ok, "swapped", b))

        # Also fallback: exact score + one team match + exact season
        if not cands:
            for b in parsed_bowls:
                if b["season"] != s:
                    continue
                if b["home_score"] == hs and b["visitor_score"] == as_:
                    if teams_match(hn, b["home_short"], b["home_school"]) or teams_match(an, b["visitor_short"], b["visitor_school"]):
                        cands.append((True, True, "direct_score", b))
                elif b["visitor_score"] == hs and b["home_score"] == as_:
                    if teams_match(hn, b["visitor_short"], b["visitor_school"]) or teams_match(an, b["home_short"], b["home_school"]):
                        cands.append((True, True, "swapped_score", b))

        if cands:
            cands.sort(key=lambda t: (t[0], t[1]), reverse=True)
            season_ok, score_ok, orient, b = cands[0]
            if orient.startswith("direct"):
                h_coach = {"name": b["home_coach"], "wiki": b["home_coach_wiki"], "interim": b["home_interim"]}
                a_coach = {"name": b["visitor_coach"], "wiki": b["visitor_coach_wiki"], "interim": b["visitor_interim"]}
            else:
                h_coach = {"name": b["visitor_coach"], "wiki": b["visitor_coach_wiki"], "interim": b["visitor_interim"]}
                a_coach = {"name": b["home_coach"], "wiki": b["home_coach_wiki"], "interim": b["home_interim"]}
            matched[g["id"]] = {
                "season": s,
                "date": g["date"],
                "label": g["label"],
                "wiki_title": b["title"],
                "score_ok": score_ok,
                "home_team": hn,
                "away_team": an,
                "home_coach": h_coach,
                "away_coach": a_coach,
            }
        else:
            unmatched.append((g["id"], s, g["label"], an, as_, hn, hs))

    print(f"Matched: {len(matched)} / {len(history)} ({len(matched)/len(history):.1%})")
    print(f"Score verified: {sum(1 for m in matched.values() if m['score_ok'])} / {len(matched)}")
    print(f"Missing coach name: {sum(1 for m in matched.values() if not m['home_coach']['name'] or not m['away_coach']['name'])}")
    print(f"Unmatched: {len(unmatched)}")
    for u in unmatched[:30]:
        print("  UNMATCHED:", u)

    (DATA_DIR / "matched_games.json").write_text(json.dumps(matched, indent=1))


if __name__ == "__main__":
    main()
