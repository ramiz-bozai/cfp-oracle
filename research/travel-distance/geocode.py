#!/usr/bin/env python3
"""Geocode all unique (city, state, country) locations from cached ESPN game and team venues.

Uses Open-Meteo Geocoding API (no API key required), with OpenStreetMap Nominatim as fallback.
Caches results to research/travel-distance/data/geocodes.json.
"""
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
HEADERS = {"User-Agent": "cfp-oracle-travel-distance-research/1.0"}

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

# Known ESPN API omission: 2019 SoFi Hawai'i Bowl (Aloha Stadium, Honolulu, HI)
MANUAL_GAME_ADDRESS = {
    "401135269": {"city": "Honolulu", "state": "HI", "country": "USA"},
}


def loc_key(city: str, state: str | None, country: str | None) -> str:
    c = (city or "").strip()
    s = (state or "").strip()
    co = (country or "USA").strip()
    return f"{c}|{s}|{co}"


def geocode_open_meteo(city: str, state: str | None, country: str | None) -> dict | None:
    params = {"name": city, "count": 20, "language": "en", "format": "json"}
    url = "https://geocoding-api.open-meteo.com/v1/search?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    results = data.get("results") or []

    state_full = US_STATES.get((state or "").upper(), state or "")
    target_cc = "US" if (country or "USA").upper() in ("USA", "US", "UNITED STATES") else None

    for r in results:
        if target_cc and r.get("country_code") != target_cc:
            continue
        if state_full and (r.get("admin1") or "").lower() != state_full.lower():
            continue
        if not target_cc and country and (r.get("country") or "").lower() != country.lower():
            continue
        if (r.get("name") or "").lower() != city.lower():
            continue
        return {
            "lat": round(float(r["latitude"]), 5),
            "lon": round(float(r["longitude"]), 5),
            "matched_name": r.get("name"),
            "matched_admin1": r.get("admin1"),
            "matched_country": r.get("country"),
            "source": "open-meteo",
        }
    return None


def geocode_nominatim(city: str, state: str | None, country: str | None) -> dict | None:
    parts = [p for p in [city, state, country] if p]
    q = ", ".join(parts)
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(
        {"q": q, "format": "json", "limit": 1}
    )
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        results = json.loads(resp.read().decode("utf-8"))
    time.sleep(1.1)  # polite Nominatim rate limit
    if not results:
        return None
    r = results[0]
    return {
        "lat": round(float(r["lat"]), 5),
        "lon": round(float(r["lon"]), 5),
        "matched_name": r.get("display_name"),
        "matched_admin1": state,
        "matched_country": country,
        "source": "nominatim",
    }


def main():
    gv = json.loads((DATA_DIR / "espn_game_venues.json").read_text())
    tv = json.loads((DATA_DIR / "espn_team_venues.json").read_text())

    needed = {}
    for gid, v in gv.items():
        addr = v.get("address") or {}
        if not addr.get("city") and gid in MANUAL_GAME_ADDRESS:
            addr = MANUAL_GAME_ADDRESS[gid]
        k = loc_key(addr.get("city"), addr.get("state"), addr.get("country"))
        needed[k] = (addr.get("city"), addr.get("state"), addr.get("country"))

    for tid, v in tv.items():
        addr = v.get("address") or {}
        k = loc_key(addr.get("city"), addr.get("state"), addr.get("country"))
        needed[k] = (addr.get("city"), addr.get("state"), addr.get("country"))

    cache_path = DATA_DIR / "geocodes.json"
    geocodes = json.loads(cache_path.read_text()) if cache_path.exists() else {}

    to_fetch = [k for k in sorted(needed) if k not in geocodes]
    print(f"Unique locations: {len(needed)}, to geocode: {len(to_fetch)}")

    failed = []
    for i, k in enumerate(to_fetch, 1):
        city, state, country = needed[k]
        res = geocode_open_meteo(city, state, country)
        if res is None:
            res = geocode_nominatim(city, state, country)
        if res is None:
            failed.append(k)
        else:
            geocodes[k] = res
        if i % 25 == 0 or i == len(to_fetch):
            print(f"  geocoded {i}/{len(to_fetch)}")

    cache_path.write_text(json.dumps(dict(sorted(geocodes.items())), indent=2) + "\n")
    print(f"Done. Failed: {len(failed)} {failed}")


if __name__ == "__main__":
    main()
