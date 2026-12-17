#!/usr/bin/env python3
"""Collect and cache ESPN game venues, team home venues, and elevations for the altitude lens."""
import concurrent.futures
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {"User-Agent": "cfp-oracle-elevation-research/1.0"}
M_TO_FT = 3.280839895

US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri",
    "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey",
    "NM": "New Mexico", "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio",
    "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
    "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
    "DC": "District of Columbia",
}

# Fallback for the 1 game (2019 Hawai'i Bowl) where ESPN's API omits gameInfo.venue.
GAME_VENUE_FALLBACKS = {
    "401135269": {
        "id": "3610",
        "fullName": "Aloha Stadium",
        "address": {"city": "Honolulu", "state": "HI", "country": "USA"},
        "indoor": False,
        "grass": False,
        "note": "ESPN API returned venue=null; 2019 SoFi Hawai'i Bowl was played at Aloha Stadium, Honolulu, HI",
    }
}

# City name normalization for Open-Meteo geocoding where ESPN uses non-standard city strings.
CITY_ALIASES = {
    ("USAF Academy", "CO"): ("Air Force Academy", "CO"),
    ("Chestnut Hill", "MA"): ("Chestnut Hill", "MA"),
    ("University Park", "PA"): ("State College", "PA"),
    ("University", "MS"): ("Oxford", "MS"),
    ("Mississippi State", "MS"): ("Starkville", "MS"),
    ("Notre Dame", "IN"): ("South Bend", "IN"),
    ("Stanford", "CA"): ("Stanford", "CA"),
    ("Storrs", "CT"): ("Storrs", "CT"),
    ("West Point", "NY"): ("West Point", "NY"),
}


def fetch_json(url, retries=4, timeout=15):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(1.5 * (2 ** attempt))
                continue
            raise
        except Exception:
            if attempt < retries - 1:
                time.sleep(1.0 * (2 ** attempt))
                continue
            raise


def collect_game_venues(games):
    out_path = DATA_DIR / "game_venues.json"
    cached = json.loads(out_path.read_text()) if out_path.exists() else {}
    missing = [g["id"] for g in games if g["id"] not in cached]
    print(f"Game venues: {len(cached)} cached, {len(missing)} to fetch")
    if missing:
        def fetch_one(gid):
            url = f"https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary?event={gid}"
            try:
                d = fetch_json(url)
                v = d.get("gameInfo", {}).get("venue")
                if not v:
                    comps = d.get("header", {}).get("competitions", [])
                    if comps:
                        v = comps[0].get("venue")
                if v:
                    return gid, {
                        "id": v.get("id"),
                        "fullName": v.get("fullName"),
                        "address": v.get("address", {}),
                        "indoor": v.get("indoor"),
                        "grass": v.get("grass"),
                    }
                return gid, None
            except Exception as e:
                return gid, {"error": str(e)}

        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
            for i, (gid, info) in enumerate(ex.map(fetch_one, missing), 1):
                cached[gid] = info
                if i % 50 == 0 or i == len(missing):
                    print(f"  fetched {i}/{len(missing)} games")
                    out_path.write_text(json.dumps(cached, indent=2, sort_keys=True) + "\n")
        out_path.write_text(json.dumps(cached, indent=2, sort_keys=True) + "\n")
    return cached


def collect_team_venues(games):
    out_path = DATA_DIR / "team_venues.json"
    cached = json.loads(out_path.read_text()) if out_path.exists() else {}
    teams = {}
    for g in games:
        for side in ("home", "away"):
            t = g[side]
            teams[str(t["id"])] = {"abbr": t["abbr"], "name": t["name"]}
    bracket_ids = ["61", "254", "87", "154", "251", "2633", "2390", "252", "84", "2641", "2294", "68"]
    for bid in bracket_ids:
        teams.setdefault(bid, {"abbr": "", "name": ""})

    missing = [tid for tid in teams if tid not in cached]
    print(f"Team venues: {len(cached)} cached, {len(missing)} to fetch")
    if missing:
        def fetch_one(tid):
            url = f"https://sports.core.api.espn.com/v2/sports/football/leagues/college-football/teams/{tid}"
            try:
                d = fetch_json(url)
                v = d.get("venue", {})
                return tid, {
                    "name": d.get("displayName") or teams[tid]["name"],
                    "location": d.get("location"),
                    "abbr": d.get("abbreviation") or teams[tid]["abbr"],
                    "venue_id": v.get("id"),
                    "venue_name": v.get("fullName"),
                    "address": v.get("address", {}),
                }
            except Exception as e:
                return tid, {"name": teams[tid]["name"], "error": str(e)}

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
            for i, (tid, info) in enumerate(ex.map(fetch_one, missing), 1):
                cached[tid] = info
                if i % 30 == 0 or i == len(missing):
                    print(f"  fetched {i}/{len(missing)} teams")
                    out_path.write_text(json.dumps(cached, indent=2, sort_keys=True) + "\n")
        out_path.write_text(json.dumps(cached, indent=2, sort_keys=True) + "\n")
    return cached


def loc_key(addr):
    city = (addr.get("city") or "").strip()
    state = (addr.get("state") or "").strip()
    country = (addr.get("country") or "USA").strip()
    if country in ("US", ""):
        country = "USA"
    return f"{city}|{state}|{country}"


def geocode_open_meteo(city, state, country):
    q_city, q_state = CITY_ALIASES.get((city, state), (city, state))
    cc = "US" if country == "USA" else ("BS" if country == "Bahamas" else "")
    params = {"name": q_city, "count": 10, "language": "en", "format": "json"}
    if cc:
        params["countryCode"] = cc
    url = "https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode(params)
    d = fetch_json(url)
    results = d.get("results") or []
    state_full = US_STATES.get(q_state, q_state)
    # Match exact state if US
    if cc == "US" and state_full:
        for r in results:
            if (r.get("admin1") or "").lower() == state_full.lower():
                return r
    if results:
        return results[0]
    return None


def fetch_usgs_elev_ft(lat, lon):
    url = f"https://epqs.nationalmap.gov/v1/json?x={lon}&y={lat}&wkid=4326&units=Feet"
    d = fetch_json(url, retries=3, timeout=15)
    val = d.get("value")
    if val is not None and float(val) > -1000:
        return round(float(val), 1)
    return None


def collect_locations(gv, tv):
    out_path = DATA_DIR / "locations.json"
    cached = json.loads(out_path.read_text()) if out_path.exists() else {}

    all_keys = set()
    for gid, v in gv.items():
        if not v:
            v = GAME_VENUE_FALLBACKS.get(gid)
        if v and v.get("address"):
            all_keys.add(loc_key(v["address"]))
    for v in tv.values():
        if v and v.get("address"):
            all_keys.add(loc_key(v["address"]))

    missing = sorted(k for k in all_keys if k not in cached or cached[k].get("elev_ft") is None)
    print(f"Locations: {len(all_keys)} total, {len(missing)} to resolve")
    if not missing:
        return cached

    def resolve_one(k):
        city, state, country = k.split("|")
        r = geocode_open_meteo(city, state, country)
        if not r:
            return k, {"city": city, "state": state, "country": country, "error": "geocode_not_found"}
        lat = r["latitude"]
        lon = r["longitude"]
        om_elev_m = r.get("elevation")
        om_elev_ft = round(om_elev_m * M_TO_FT, 1) if om_elev_m is not None else None
        usgs_ft = None
        if om_elev_ft is None and country == "USA":
            try:
                usgs_ft = fetch_usgs_elev_ft(lat, lon)
            except Exception:
                usgs_ft = None
        elev_ft = om_elev_ft if om_elev_ft is not None else usgs_ft
        return k, {
            "city": city,
            "state": state,
            "country": country,
            "matched_name": r.get("name"),
            "matched_admin1": r.get("admin1"),
            "lat": lat,
            "lon": lon,
            "om_elev_m": om_elev_m,
            "usgs_elev_ft": usgs_ft,
            "elev_ft": elev_ft,
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for i, (k, info) in enumerate(ex.map(resolve_one, missing), 1):
            cached[k] = info
            if i % 25 == 0 or i == len(missing):
                print(f"  resolved {i}/{len(missing)} locations")
                out_path.write_text(json.dumps(cached, indent=2, sort_keys=True) + "\n")
    out_path.write_text(json.dumps(cached, indent=2, sort_keys=True) + "\n")
    return cached


if __name__ == "__main__":
    games = json.loads((ROOT / "src/data/history.json").read_text())
    gv = collect_game_venues(games)
    tv = collect_team_venues(games)
    locs = collect_locations(gv, tv)
    errs = [k for k, v in locs.items() if "error" in v or v.get("elev_ft") is None]
    print(f"Locations resolved: {len(locs) - len(errs)}/{len(locs)}; errors: {errs}")
