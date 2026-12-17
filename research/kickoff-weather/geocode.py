#!/usr/bin/env python3
"""Step 1b: Geocode all unique game venue cities and team home cities using Open-Meteo Geocoding API."""
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
HEADERS = {"User-Agent": "Mozilla/5.0 (cfp-oracle-research)"}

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

# Fallback manual coordinates only for places where geocoding API might not find the campus/town name
MANUAL_FALLBACKS = {
    ("University Park", "PA", "USA"): (40.8122, -77.8561),
    ("Notre Dame", "IN", "USA"): (41.6984, -86.2339),
    ("Chestnut Hill", "MA", "USA"): (42.3355, -71.1685),
    ("West Point", "NY", "USA"): (41.3875, -73.9640),
    ("USAF Academy", "CO", "USA"): (38.9969, -104.8436),
    ("Air Force Academy", "CO", "USA"): (38.9969, -104.8436),
    ("Stanford", "CA", "USA"): (37.4346, -122.1611),
    ("Storrs", "CT", "USA"): (41.8084, -72.2495),
    ("East Hartford", "CT", "USA"): (41.7595, -72.6188),
    ("Nassau", "", "Bahamas"): (25.0443, -77.3554),
}


def geocode_one(city, state, country):
    key = (city, state, country)
    if key in MANUAL_FALLBACKS:
        lat, lon = MANUAL_FALLBACKS[key]
        return {"lat": lat, "lon": lon, "source": "manual"}

    q = urllib.parse.urlencode({"name": city, "count": 20, "language": "en", "format": "json"})
    url = f"https://geocoding-api.open-meteo.com/v1/search?{q}"
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as r:
        data = json.loads(r.read())

    results = data.get("results") or []
    state_full = US_STATES.get(state, state)
    cc = "US" if country in ("USA", "US", "") and state in US_STATES else None

    for res in results:
        if cc and res.get("country_code") != cc:
            continue
        if state_full and res.get("admin1") != state_full:
            continue
        return {
            "lat": round(res["latitude"], 4),
            "lon": round(res["longitude"], 4),
            "matched": f"{res.get('name')}, {res.get('admin1')}, {res.get('country_code')}",
            "source": "open-meteo-geocoding",
        }

    # Relaxed match: country match + substring state
    for res in results:
        if country and country.lower() in (res.get("country") or "").lower():
            return {
                "lat": round(res["latitude"], 4),
                "lon": round(res["longitude"], 4),
                "matched": f"{res.get('name')}, {res.get('admin1')}, {res.get('country_code')}",
                "source": "open-meteo-geocoding-relaxed",
            }
    return None


def main():
    vd = json.loads((DATA_DIR / "venue_details.json").read_text())
    tv = json.loads((DATA_DIR / "team_venues.json").read_text())

    locs = set()
    for v in vd.values():
        a = v.get("address") or {}
        locs.add((a.get("city") or "", a.get("state") or "", a.get("country") or "USA"))
    for t in tv.values():
        a = t.get("address") or {}
        locs.add((a.get("city") or "", a.get("state") or "", a.get("country") or "USA"))

    out_path = DATA_DIR / "geocoded_locations.json"
    geo = json.loads(out_path.read_text()) if out_path.exists() else {}

    missing = []
    for city, state, country in sorted(locs):
        k = f"{city}|{state}|{country}"
        if k in geo and geo[k]:
            continue
        res = geocode_one(city, state, country)
        if res:
            geo[k] = res
        else:
            missing.append((city, state, country))
        time.sleep(0.05)

    out_path.write_text(json.dumps(geo, indent=2))
    print(f"Geocoded {len(geo)}/{len(locs)} unique locations. Missing: {len(missing)}")
    if missing:
        print("Missing locations:", missing)


if __name__ == "__main__":
    main()
