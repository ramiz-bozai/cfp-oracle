#!/usr/bin/env python3
"""Build coaching turmoil features for the 487 bowl/playoff games (2014-2025)
in src/data/history.json using cached Wikipedia coaching-change records.

Pre-registered primary specification:
  For each team entering a bowl/playoff game on UTC date `gdate`, using ONLY
  coaching changes with `date < gdate` (strict no-lookahead):
    - +2.0 if the regular-season head coach departed/was fired/replaced before
           the bowl and an interim or newly hired December HC coaches the bowl
           (HC_ABSENT).
    - +1.0 if the head coach announced departure/retirement/hiring elsewhere
           before the bowl but stayed to coach the bowl (HC_LAME_DUCK), OR if
           an in-season interim (taking over after a Sep-Nov firing/resignation)
           was already promoted to permanent HC before the bowl
           (HC_PROMOTED_INTERIM).
    - +1.0 per offensive or defensive coordinator (OC/DC/co-OC/co-DC) hired away
           as an external FBS head coach with announcement date < gdate
           (COORD_POACHED).
  Preseason permanent transitions (May-Aug, non-interim, e.g. 2017 Oklahoma)
  are excluded (0.0).

  Signed game feature:
    x = T(away) - T(home)
  Positive x means the away team has more coaching turmoil, favoring HOME.
"""
import csv
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
REPO = ROOT.parent.parent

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


def clean_wiki_short(s: str) -> str:
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", s, flags=re.S | re.I)
    s = re.sub(r"\[\[[^|\]]+\|([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"\[\[([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", s).strip()


def year_in_range(yr_str: str, target: int) -> bool:
    yr_str = yr_str.replace("\u2013", "-").replace("\u2014", "-")
    for m in re.finditer(r"(\d{4})(?:\s*-\s*(\d{2,4}|present))?", yr_str, flags=re.I):
        y1 = int(m.group(1))
        y2_s = m.group(2)
        if not y2_s:
            y2 = y1
        elif y2_s.lower() == "present":
            y2 = 2030
        elif len(y2_s) == 2:
            y2 = (y1 // 100) * 100 + int(y2_s)
        else:
            y2 = int(y2_s)
        if y1 <= target <= y2:
            return True
    return False


def is_coord_role(text: str) -> bool:
    t = text.lower()
    if "special teams" in t and not ("offensive" in t or "defensive" in t or re.search(r"\b(oc|dc)\b", t)):
        return False
    if "recruiting coordinator" in t and not ("offensive" in t or "defensive" in t or re.search(r"\b(oc|dc)\b", t)):
        return False
    if re.search(r"(run|pass|passing)\s+game\s+coordinator", t):
        if not ("offensive coordinator" in t or "defensive coordinator" in t or re.search(r"\b(oc|dc)\b", t)):
            return False
    return bool(
        re.search(
            r"offensive coordinator|defensive coordinator|co-offensive coordinator|co-defensive coordinator|\b(oc|dc|co-oc|co-dc)\b",
            t,
        )
    )


def build_fbs_name_map(history: list[dict]) -> dict[str, str]:
    fbs = {}
    for g in history:
        for s in ("home", "away"):
            nm = g[s]["name"]
            fbs[norm(nm)] = norm(nm)
    extras = {
        "miami (fl)": "miami",
        "ole miss": "ole miss",
        "mississippi": "ole miss",
        "pitt": "pittsburgh",
        "uconn": "connecticut",
        "appalachian state": "appalachian state",
        "florida atlantic": "florida atlantic",
        "western kentucky": "western kentucky",
        "south florida": "south florida",
        "central florida": "ucf",
        "nc state": "nc state",
        "north carolina state": "nc state",
        "usc": "usc",
        "ucla": "ucla",
        "lsu": "lsu",
        "byu": "byu",
        "tcu": "tcu",
        "smu": "smu",
        "ucf": "ucf",
        "unlv": "unlv",
        "uab": "uab",
        "utsa": "utsa",
        "utep": "utep",
        "fiu": "florida international",
        "georgia": "georgia",
        "utah": "utah",
        "notre dame": "notre dame",
        "wake forest": "wake forest",
        "texas": "texas",
        "tennessee": "tennessee",
        "indiana": "indiana",
        "texas tech": "texas tech",
        "iowa": "iowa",
        "boise state": "boise state",
    }
    fbs.update(extras)
    return fbs


def match_school_prefix(text: str, fbs_map: dict[str, str]) -> str | None:
    t = norm(re.sub(r"\(.*?\)", "", text))
    for cand in sorted(fbs_map.keys(), key=len, reverse=True):
        if t == cand or t.startswith(cand + " "):
            return fbs_map[cand]
    return None


def extract_poached_coordinators(
    recs: list[dict],
    cinfo: dict,
    fbs_map: dict[str, str],
    max_season: int = 2026,
) -> dict[tuple[int, str], list[dict]]:
    """Return (season, norm_source_school) -> list of poached coordinator events."""
    by_st: dict[tuple[int, str], list[dict]] = {}
    for r in recs:
        if r["season"] > max_season or not r["date"] or not r["replacement"]:
            continue
        rep = r["replacement"]
        if "interim" in rep.lower():
            continue
        rep_clean = re.sub(r"\s*\([^)]*\)", "", rep).strip()
        hiring_school = norm(r["school"])
        src_school = None
        src_role = None
        if r["season"] >= 2021 and r["previous_position"]:
            pp = r["previous_position"]
            if is_coord_role(pp):
                src_school = match_school_prefix(pp, fbs_map)
                src_role = pp
        elif r["season"] <= 2020 and rep_clean in cinfo:
            wt = cinfo[rep_clean]["wikitext"]
            yrs = dict(re.findall(r"coach_years(\d+)\s*=\s*(.+)", wt))
            tms = dict(re.findall(r"coach_team(\d+)\s*=\s*(.+)", wt))
            for k in sorted(yrs, key=int):
                if year_in_range(yrs[k], r["season"]):
                    tm_clean = clean_wiki_short(tms.get(k, ""))
                    if is_coord_role(tm_clean):
                        sc = match_school_prefix(tm_clean, fbs_map)
                        if sc and sc != hiring_school:
                            src_school = sc
                            src_role = tm_clean
                            break
        if src_school and src_school != hiring_school:
            by_st.setdefault((r["season"], src_school), []).append(
                {
                    "coach": rep_clean,
                    "hired_by": r["school"],
                    "date": r["date"],
                    "role": src_role,
                }
            )
    return by_st


def classify_hc_turmoil(
    season: int,
    school_norm: str,
    gdate: str,
    hc_rows: list[dict],
    ts_info: dict,
) -> tuple[float, str, list[dict]]:
    """Classify head coaching turmoil strictly before gdate.
    Returns (score, label, matched_rows).
    """
    pre = [r for r in hc_rows if r["date"] and r["date"] < gdate]
    if not pre:
        return 0.0, "NONE", []

    all_text = " ".join(
        f"{r['outgoing_coach']} {r['reason']} {r['replacement']}" for r in pre
    ).lower()
    reasons_text = " ".join(r["reason"] for r in pre).lower()
    earliest_month = min(int(r["date"][5:7]) for r in pre)

    # 1. Exclude preseason permanent transitions (May-Aug, non-interim, e.g. 2017 Oklahoma)
    if earliest_month in (5, 6, 7, 8) and "interim" not in all_text and len(pre) == 1:
        # Check if replacement was promoted later in season (e.g. 2023 Northwestern David Braun)
        if "named full-time" not in all_text and "initially interim" not in all_text:
            return 0.0, "PRESEASON_PERMANENT", pre

    # Check team-season infobox for head_coach2 (second head coach during the season/bowl)
    wt = ts_info.get(f"{season}|{school_norm}", {}).get("wikitext", "")
    hc2 = re.findall(r"\|\s*head_coach2\s*=\s*(.+)", wt, flags=re.I)
    has_hc2 = bool(hc2 and hc2[0].strip())

    # 2. Explicit lame-duck HC staying to coach the bowl
    if any(
        phrase in reasons_text
        for phrase in (
            "effective after",
            "effective at end of season",
            "after the season",
            "after bowl",
        )
    ):
        return 1.0, "HC_LAME_DUCK", pre

    # If infobox has no second HC AND no interim is mentioned, outgoing HC coached the bowl
    if not has_hc2 and "interim" not in all_text:
        if "named full-time" in all_text or "initially interim" in all_text:
            return 1.0, "HC_PROMOTED_INTERIM", pre
        return 1.0, "HC_LAME_DUCK", pre

    # 3. In-season firing/resignation (Sep-Nov 15) where interim was promoted to permanent HC
    #    before the bowl (single row, no external permanent replacement taking over for bowl)
    earliest_date = min(r["date"] for r in pre)
    if len(pre) == 1 and earliest_date <= f"{season}-11-15" and "interim" not in pre[0]["outgoing_coach"].lower():
        if "interim" not in pre[0]["replacement"].lower() or "named full" in all_text or "named permanent" in all_text:
            return 1.0, "HC_PROMOTED_INTERIM", pre

    # 4. Otherwise: HC departed/fired/replaced before the bowl and an interim or newly hired
    #    December HC is coaching the bowl game
    return 2.0, "HC_ABSENT", pre


def main():
    history = json.loads((REPO / "src/data/history.json").read_text())
    recs = json.loads((DATA / "wiki_coaching_changes.json").read_text())
    cinfo = json.loads((DATA / "coach_infoboxes_2014_2020.json").read_text())
    ts_info = json.loads((DATA / "team_season_infoboxes.json").read_text())

    fbs_map = build_fbs_name_map(history)
    hc_by_st: dict[tuple[int, str], list[dict]] = {}
    for r in recs:
        hc_by_st.setdefault((r["season"], norm(r["school"])), []).append(r)

    coord_by_st = extract_poached_coordinators(recs, cinfo, fbs_map, max_season=2025)

    details = []
    rows_primary = []
    rows_hc_only = []
    rows_hc_absent = []

    counts = {"HC_ABSENT": 0, "HC_LAME_DUCK": 0, "HC_PROMOTED_INTERIM": 0, "COORD_POACHED": 0}
    nonzero_games = 0

    for g in history:
        gdate = g["date"][:10]
        season = g["season"]
        sides = {}
        for side in ("home", "away"):
            t = g[side]
            sn = norm(t["name"])
            hc_score, hc_label, hc_ev = classify_hc_turmoil(
                season, sn, gdate, hc_by_st.get((season, sn), []), ts_info
            )
            if hc_label in counts:
                counts[hc_label] += 1

            c_evs = [c for c in coord_by_st.get((season, sn), []) if c["date"] < gdate]
            # Deduplicate by coach name just in case
            seen_c = set()
            c_unique = []
            for c in c_evs:
                if c["coach"] not in seen_c:
                    seen_c.add(c["coach"])
                    c_unique.append(c)
            coord_score = float(len(c_unique))
            counts["COORD_POACHED"] += len(c_unique)

            sides[side] = {
                "team": t["name"],
                "hc_score": hc_score,
                "hc_label": hc_label,
                "coord_score": coord_score,
                "coord_events": c_unique,
                "total": hc_score + coord_score,
            }

        x_primary = sides["away"]["total"] - sides["home"]["total"]
        x_hc_only = sides["away"]["hc_score"] - sides["home"]["hc_score"]
        x_hc_absent = (1.0 if sides["away"]["hc_label"] == "HC_ABSENT" else 0.0) - (
            1.0 if sides["home"]["hc_label"] == "HC_ABSENT" else 0.0
        )

        if x_primary != 0:
            nonzero_games += 1

        rows_primary.append((g["id"], f"{x_primary:.1f}"))
        rows_hc_only.append((g["id"], f"{x_hc_only:.1f}"))
        rows_hc_absent.append((g["id"], f"{x_hc_absent:.1f}"))
        details.append(
            {
                "id": g["id"],
                "season": season,
                "date": gdate,
                "label": g["label"],
                "home": sides["home"],
                "away": sides["away"],
                "x": x_primary,
            }
        )

    # Write primary feature.csv
    with open(ROOT / "feature.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "x"])
        w.writerows(rows_primary)

    # Write secondary ablation CSVs into data/ for transparency
    for fname, rlist in [
        ("ablation_hc_only.csv", rows_hc_only),
        ("ablation_hc_absent_binary.csv", rows_hc_absent),
    ]:
        with open(DATA / fname, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "x"])
            w.writerows(rlist)

    (DATA / "game_turmoil_details.json").write_text(json.dumps(details, indent=2) + "\n")

    print(f"Built feature.csv for {len(rows_primary)} games (nonzero x: {nonzero_games}/{len(rows_primary)} = {nonzero_games/len(rows_primary):.1%})")
    print("Team-game event counts:", counts)


if __name__ == "__main__":
    main()
