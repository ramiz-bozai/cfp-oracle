#!/usr/bin/env python3
"""Collect 247Sports Composite Team Recruiting Rankings for 2011-2026 via Chrome CDP.

Caches one JSON file per recruiting class year under research/recruiting-talent/data/.
Requires Chrome running with CDP enabled on http://localhost:29229 (already open on a
247sports.com page or navigable to one).
"""
import asyncio
import json
import re
import urllib.request
from pathlib import Path

import websockets

DATA_DIR = Path(__file__).resolve().parent / "data"
YEARS = list(range(2011, 2027))
CDP_URL = "http://localhost:29229/json"


async def collect():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(CDP_URL) as r:
        targets = json.loads(r.read().decode())
    page = next((t for t in targets if t["type"] == "page"), None)
    if not page:
        raise RuntimeError("No Chrome page target found on CDP port 29229")

    async with websockets.connect(page["webSocketDebuggerUrl"], max_size=50 * 1024 * 1024) as ws:
        mid = 0

        async def call(method, params=None):
            nonlocal mid
            mid += 1
            await ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
            while True:
                msg = json.loads(await ws.recv())
                if msg.get("id") == mid:
                    return msg

        await call("Page.enable")
        # Ensure we are on 247sports.com origin so same-origin fetch works with cookies
        cur = await call("Runtime.evaluate", {"expression": "location.hostname", "returnByValue": True})
        if "247sports.com" not in (cur.get("result", {}).get("result", {}).get("value") or ""):
            await call("Page.navigate", {"url": "https://247sports.com/season/2024-football/CompositeTeamRankings/"})
            await asyncio.sleep(6)

        for yr in YEARS:
            out_path = DATA_DIR / f"247_composite_{yr}.json"
            if out_path.exists():
                existing = json.loads(out_path.read_text())
                if len(existing) >= 100:
                    print(f"{yr}: cached ({len(existing)} teams)")
                    continue

            js = f"""
            (async () => {{
                const rows = [];
                for (let p = 1; p <= 8; p++) {{
                    const url = `https://247sports.com/season/{yr}-football/compositeteamrankings/?ViewPath=~%2FViews%2FSkyNet%2FInstitutionRanking%2F_SimpleSetForSeason.ascx&Page=${{p}}`;
                    const r = await fetch(url);
                    if (!r.ok) break;
                    const html = await r.text();
                    const doc = new DOMParser().parseFromString(html, "text/html");
                    const items = Array.from(doc.querySelectorAll("li.rankings-page__list-item"));
                    if (items.length === 0) break;
                    for (const li of items) {{
                        const rankTxt = li.querySelector(".rank-column .primary")?.textContent.trim() || "";
                        const link = li.querySelector(".team a.rankings-page__name-link");
                        const name = link?.textContent.trim() || "";
                        const href = link?.getAttribute("href") || "";
                        const totalTxt = li.querySelector(".total")?.textContent.trim() || "";
                        const avgTxt = li.querySelector(".avg")?.textContent.trim() || "";
                        const stars = Array.from(li.querySelectorAll(".star-commits-list li div")).map(d => d.textContent.trim());
                        const ptsTxt = li.querySelector(".points a, .points")?.textContent.trim() || "";
                        if (name) {{
                            rows.push({{rankTxt, name, href, totalTxt, avgTxt, stars, ptsTxt}});
                        }}
                    }}
                    if (items.length < 50) break;
                }}
                return JSON.stringify(rows);
            }})()
            """
            res = await call("Runtime.evaluate", {"expression": js, "awaitPromise": True, "returnByValue": True})
            raw_rows = json.loads(res["result"]["result"]["value"])

            cleaned = []
            seen_slugs = set()
            for r in raw_rows:
                m_slug = re.search(r"/college/([^/]+)/", r["href"])
                slug = m_slug.group(1) if m_slug else r["name"].lower().replace(" ", "-")
                if slug in seen_slugs:
                    continue
                seen_slugs.add(slug)

                def to_int(s):
                    m = re.search(r"\d+", s or "")
                    return int(m.group(0)) if m else 0

                def to_float(s):
                    m = re.search(r"\d+(?:\.\d+)?", s or "")
                    return float(m.group(0)) if m else None

                stars = r["stars"] if len(r["stars"]) >= 3 else ["0", "0", "0"]
                cleaned.append({
                    "year": yr,
                    "rank": to_int(r["rankTxt"]),
                    "team": r["name"],
                    "slug": slug,
                    "commits": to_int(r["totalTxt"]),
                    "avg_rating": to_float(r["avgTxt"]),
                    "stars_5": to_int(stars[0]),
                    "stars_4": to_int(stars[1]),
                    "stars_3": to_int(stars[2]),
                    "points": to_float(r["ptsTxt"]),
                })

            out_path.write_text(json.dumps(cleaned, indent=2) + "\n")
            print(f"{yr}: fetched {len(cleaned)} teams")
            await asyncio.sleep(0.5)


if __name__ == "__main__":
    asyncio.run(collect())
