#!/usr/bin/env python3
"""Parse cached Wikipedia FBS season 'Coaching changes' wikitext tables (2014-2026)
into structured JSON for coaching turmoil analysis.
"""
import json
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WIKI_DIR = ROOT / "data" / "wiki_seasons"
OUT_JSON = ROOT / "data" / "wiki_coaching_changes.json"


def strip_refs(text: str) -> str:
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text, flags=re.S | re.I)
    text = re.sub(r"<ref[^/]*/>", "", text, flags=re.S | re.I)
    text = re.sub(r"\{\{efn[^}]*\}\}", "", text, flags=re.S | re.I)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    return text


def clean_wiki(text: str) -> str:
    text = strip_refs(text)
    # Handle {{dts|YYYY|M|D}} or {{dts|format=...|YYYY|M|D}}
    def repl_dts(m):
        parts = [p.strip() for p in m.group(1).split("|") if "=" not in p and p.strip()]
        if len(parts) >= 3 and parts[0].isdigit():
            try:
                dt = datetime(int(parts[0]), int(parts[1]), int(parts[2]))
                return dt.strftime("%B %d, %Y")
            except ValueError:
                pass
        return " ".join(parts)

    text = re.sub(r"\{\{dts\|([^}]+)\}\}", repl_dts, text, flags=re.I)
    # Handle {{sortname|First|Last|...}}
    def repl_sortname(m):
        parts = [p.strip() for p in m.group(1).split("|") if "=" not in p and p.strip()]
        return " ".join(parts[:2])

    text = re.sub(r"\{\{sortname\|([^}]+)\}\}", repl_sortname, text, flags=re.I)
    # Handle {{nowrap|...}}
    text = re.sub(r"\{\{nowrap\|([^}]+)\}\}", r"\1", text, flags=re.I)
    # Handle [[Target|Display]] -> Display, [[Target]] -> Target
    text = re.sub(r"\[\[[^|\]]+\|([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    # Remove remaining simple templates
    text = re.sub(r"\{\{[^}]+\}\}", "", text)
    # Remove HTML tags like <br>, <small>
    text = re.sub(r"<br\s*/?>", "; ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    # Strip wiki bold/italic
    text = text.replace("'''", "").replace("''", "")
    # Collapse whitespace
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_date(date_str: str, season: int) -> str | None:
    s = date_str.strip()
    s_clean = re.sub(r"\(.*?\)", "", s).strip()
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%Y-%m-%d", "%B %d %Y", "%b %d %Y"):
        try:
            return datetime.strptime(s_clean, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    m = re.search(
        r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2}),?\s+(\d{4})",
        s,
    )
    if m:
        try:
            return datetime.strptime(f"{m.group(1)} {m.group(2)}, {m.group(3)}", "%B %d, %Y").strftime("%Y-%m-%d")
        except ValueError:
            pass
    # Month Day without year (e.g., 2018 table)
    m2 = re.search(
        r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{1,2})\b",
        s,
    )
    if m2:
        dt = datetime.strptime(f"{m2.group(1)} {m2.group(2)}, {season}", "%B %d, %Y")
        yr = season if dt.month >= 5 else season + 1
        return dt.replace(year=yr).strftime("%Y-%m-%d")
    return None


def split_row_cells(row_text: str) -> list[str]:
    """Split a MediaWiki table row into cells, handling both || and newline | styles."""
    # First protect [[...|...]] and {{...|...}} by replacing | inside brackets/braces
    protected = []
    depth_sq = 0
    depth_cu = 0
    i = 0
    n = len(row_text)
    while i < n:
        ch = row_text[i]
        if row_text[i : i + 2] == "[[":
            depth_sq += 1
            protected.append("[[")
            i += 2
            continue
        if row_text[i : i + 2] == "]]" and depth_sq > 0:
            depth_sq -= 1
            protected.append("]]")
            i += 2
            continue
        if row_text[i : i + 2] == "{{":
            depth_cu += 1
            protected.append("{{")
            i += 2
            continue
        if row_text[i : i + 2] == "}}" and depth_cu > 0:
            depth_cu -= 1
            protected.append("}}")
            i += 2
            continue
        if ch == "|" and (depth_sq > 0 or depth_cu > 0):
            protected.append("\x00")
            i += 1
            continue
        protected.append(ch)
        i += 1

    s = "".join(protected)
    cells = []
    for line in s.splitlines():
        line = line.strip()
        if not line or line.startswith("!") or line.startswith("|-"):
            continue
        if line.startswith("|"):
            line = line[1:]
        # Split on ||
        parts = line.split("||")
        for p in parts:
            # Strip cell attributes like style="..." | value
            if "|" in p:
                p = p.split("|", 1)[1]
            cells.append(p.replace("\x00", "|").strip())
    return cells


def parse_table(table_wt: str, season: int, section_kind: str) -> list[dict]:
    # Split on |-
    raw_rows = re.split(r"\n\|-[^\n]*\n", table_wt)
    # Extract headers from the first block (or second if first is empty)
    headers = []
    data_start = 1
    for idx, block in enumerate(raw_rows):
        h_lines = [l.strip() for l in block.splitlines() if l.strip().startswith("!")]
        if h_lines:
            # Split !! if inline
            for hl in h_lines:
                hl = hl[1:]
                for h in hl.split("!!"):
                    if "|" in h and "{{" not in h.split("|", 1)[0]:
                        h = h.split("|", 1)[1]
                    headers.append(clean_wiki(h).lower())
            data_start = idx + 1
            break

    records = []
    prev_school = ""
    for block in raw_rows[data_start:]:
        if "|}" in block:
            block = block.split("|}", 1)[0]
        block = block.strip()
        if not block:
            continue
        cells = split_row_cells(block)
        if len(cells) < 4:
            continue
        cleaned = [clean_wiki(c) for c in cells]
        # Handle rowspan on School column (e.g., 2020 Southern Miss)
        if len(cleaned) == len(headers) - 1 and prev_school:
            cleaned = [prev_school] + cleaned
        row = {}
        for h, val in zip(headers, cleaned):
            row[h] = val
        school = row.get("school") or row.get("team") or cleaned[0]
        prev_school = school
        outgoing = row.get("outgoing coach") or ""
        date_raw = row.get("date") or ""
        reason = row.get("reason") or ""
        replacement = row.get("replacement") or ""
        prev_pos = row.get("previous position") or ""
        records.append(
            {
                "season": season,
                "section": section_kind,
                "school": school,
                "outgoing_coach": outgoing,
                "date_raw": date_raw,
                "date": parse_date(date_raw, season),
                "reason": reason,
                "replacement": replacement,
                "previous_position": prev_pos,
            }
        )
    return records


def parse_season_file(season: int) -> list[dict]:
    wt = (WIKI_DIR / f"{season}_coaching_changes.wikitext").read_text()
    # Split by === headings
    parts = re.split(r"(===\s*[^=]+\s*===)", wt)
    records = []
    current_kind = "combined"
    for p in parts:
        m = re.match(r"===\s*([^=]+?)\s*===", p)
        if m:
            heading = m.group(1).strip().lower()
            if "in-season" in heading or "preseason" in heading:
                current_kind = "preseason_inseason"
            elif "end of season" in heading:
                current_kind = "end_of_season"
            else:
                current_kind = heading
            continue
        # Find tables {| ... |}
        for tbl in re.findall(r"\{\|.*?\|\}", p, flags=re.S):
            records.extend(parse_table(tbl, season, current_kind))
    return records


def main():
    all_records = []
    for yr in range(2014, 2027):
        recs = parse_season_file(yr)
        missing_dates = sum(1 for r in recs if not r["date"])
        print(f"{yr}: {len(recs)} rows (missing_dates={missing_dates})")
        all_records.extend(recs)
    OUT_JSON.write_text(json.dumps(all_records, indent=2) + "\n")
    print(f"Total parsed: {len(all_records)} -> {OUT_JSON}")


if __name__ == "__main__":
    main()
