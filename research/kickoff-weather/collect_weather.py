#!/usr/bin/env python3
"""Step 2: Fetch NASA POWER (MERRA-2 reanalysis) kickoff weather for all 487 games
and 2004-2013 December climate normals for all 137 teams (strictly pre-sample, no lookahead)."""
import concurrent.futures
import json
import math
import time
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = Path(__file__).resolve().parent / "data"
HEADERS = {"User-Agent": "Mozilla/5.0 (cfp-oracle-research)"}

# Manual venue override for the single game where ESPN summary API returned empty venue:
# 401135269 = 2019 SoFi Hawai'i Bowl (Hawai'i vs BYU), played at Aloha Stadium (ESPN venue 3610)
VENUE_OVERRIDES = {
    "401135269": "3610",
}


def c_to_f(c):
    return c * 9.0 / 5.0 + 32.0


def ms_to_mph(ms):
    return ms * 2.23693629


def apparent_temp_c(t_c, rh_pct, ws10m_ms):
    """Steadman (1994) / BoM apparent temperature (same standard model used by Open-Meteo)."""
    e = (rh_pct / 100.0) * 6.105 * math.exp((17.27 * t_c) / (237.7 + t_c))
    return t_c + 0.33 * e - 0.70 * ws10m_ms - 4.00


def fetch_json(url, retries=5):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=45) as r:
                return json.loads(r.read())
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(1.5 * (attempt + 1))


def parse_utc(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def loc_key(addr):
    return f"{addr.get('city') or ''}|{addr.get('state') or ''}|{addr.get('country') or 'USA'}"


def fetch_team_climatology(tv, geo):
    out_path = DATA_DIR / "team_climate_nasa_2004_2013.json"
    clim = json.loads(out_path.read_text()) if out_path.exists() else {}

    coord_to_tids = defaultdict(list)
    for tid, t in tv.items():
        if tid in clim:
            continue
        lk = loc_key(t.get("address") or {})
        g = geo[lk]
        coord_to_tids[(g["lat"], g["lon"])].append(tid)

    coords = sorted(coord_to_tids.keys())
    print(f"Fetching NASA POWER 2004-2013 December climatology for {len(coords)} unique team locations...", flush=True)

    def fetch_one(coord):
        lat, lon = coord
        url = (
            "https://power.larc.nasa.gov/api/temporal/daily/point"
            f"?parameters=T2M,RH2M,WS10M&community=RE&longitude={lon}&latitude={lat}"
            "&start=20040101&end=20131231&format=JSON"
        )
        d = fetch_json(url)
        p = d["properties"]["parameter"]
        t2m, rh2m, ws10m = p["T2M"], p["RH2M"], p["WS10M"]
        t_vals, a_vals, w_vals = [], [], []
        for dt_str, tc in t2m.items():
            if dt_str[4:6] != "12":
                continue
            rh = rh2m.get(dt_str, -999)
            ws = ws10m.get(dt_str, -999)
            if tc > -900 and rh > -900 and ws > -900:
                t_vals.append(c_to_f(tc))
                a_vals.append(c_to_f(apparent_temp_c(tc, rh, ws)))
                w_vals.append(ms_to_mph(ws))
        return coord, {
            "lat": lat,
            "lon": lon,
            "dec_temp_mean_f": round(sum(t_vals) / len(t_vals), 2),
            "dec_apparent_mean_f": round(sum(a_vals) / len(a_vals), 2),
            "dec_wind_mean_mph": round(sum(w_vals) / len(w_vals), 2),
            "n_days": len(t_vals),
            "source": "nasa-power-merra2",
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for i, (coord, stats) in enumerate(ex.map(fetch_one, coords), 1):
            for tid in coord_to_tids[coord]:
                clim[tid] = stats
            if i % 25 == 0 or i == len(coords):
                out_path.write_text(json.dumps(clim, indent=2))
                print(f"  Climatology progress: {i}/{len(coords)} locations", flush=True)

    out_path.write_text(json.dumps(clim, indent=2))
    print(f"Team climatology complete: {len(clim)} teams", flush=True)
    return clim


def fetch_game_weather(games, gv, vd, geo):
    out_path = DATA_DIR / "game_weather.json"
    gw = json.loads(out_path.read_text()) if out_path.exists() else {}

    outdoor_todo = []
    for g in games:
        gid = g["id"]
        if gid in gw:
            continue
        vid = VENUE_OVERRIDES.get(gid) or gv[gid].get("id")
        vinfo = vd[vid]
        if vinfo.get("indoor"):
            gw[gid] = {
                "venueId": vid,
                "venueName": vinfo["fullName"],
                "indoor": True,
                "temp_f": 72.0,
                "apparent_f": 72.0,
                "wind_mph": 0.0,
                "precip_mm": 0.0,
                "source": "dome",
            }
        else:
            lk = loc_key(vinfo.get("address") or {})
            coords = geo[lk]
            dt = parse_utc(g["date"])
            outdoor_todo.append((g, vid, vinfo, coords, dt))

    out_path.write_text(json.dumps(gw, indent=2))
    print(f"Indoor games recorded: {len(gw)}; outdoor games to fetch: {len(outdoor_todo)}", flush=True)

    # Group outdoor games by (lat, lon, season) so each venue-season is 1 single API call
    groups = defaultdict(list)
    for item in outdoor_todo:
        g, vid, vinfo, coords, dt = item
        groups[(coords["lat"], coords["lon"], g["season"])].append(item)

    group_list = sorted(groups.items(), key=lambda x: x[0])
    print(f"Fetching NASA POWER hourly weather for {len(group_list)} venue-season groups...", flush=True)

    def fetch_group(entry):
        (lat, lon, season), items = entry
        dts = [it[4] for it in items]
        start_dt = min(dts).strftime("%Y%m%d")
        end_dt = (max(dts) + timedelta(days=1)).strftime("%Y%m%d")
        url = (
            "https://power.larc.nasa.gov/api/temporal/hourly/point"
            f"?parameters=T2M,RH2M,WS10M,PRECTOTCORR&community=RE&longitude={lon}&latitude={lat}"
            f"&start={start_dt}&end={end_dt}&format=JSON&time-standard=UTC"
        )
        d = fetch_json(url)
        p = d["properties"]["parameter"]
        results = []
        for g, vid, vinfo, coords, dt in items:
            dt0 = dt.replace(minute=0, second=0, microsecond=0)
            dt1 = dt0 + timedelta(hours=1)
            k0 = dt0.strftime("%Y%m%d%H")
            k1 = dt1.strftime("%Y%m%d%H")
            frac = dt.minute / 60.0

            def interp(param):
                v0, v1 = p[param][k0], p[param][k1]
                return v0 * (1.0 - frac) + v1 * frac

            tc = interp("T2M")
            rh = interp("RH2M")
            ws = interp("WS10M")
            pr = interp("PRECTOTCORR")
            app_c = apparent_temp_c(tc, rh, ws)

            results.append((
                g["id"],
                {
                    "venueId": vid,
                    "venueName": vinfo["fullName"],
                    "indoor": False,
                    "lat": lat,
                    "lon": lon,
                    "kickoff_utc": g["date"],
                    "temp_f": round(c_to_f(tc), 2),
                    "apparent_f": round(c_to_f(app_c), 2),
                    "wind_mph": round(ms_to_mph(ws), 2),
                    "rh_pct": round(rh, 1),
                    "precip_mm": round(max(0.0, pr), 3),
                    "source": "nasa-power-merra2",
                },
            ))
        return results

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for i, res_list in enumerate(ex.map(fetch_group, group_list), 1):
            for gid, rec in res_list:
                gw[gid] = rec
            if i % 30 == 0 or i == len(group_list):
                out_path.write_text(json.dumps(gw, indent=2))
                print(f"  Venue-season groups fetched: {i}/{len(group_list)} (total games cached: {len(gw)}/{len(games)})", flush=True)

    out_path.write_text(json.dumps(gw, indent=2))
    print(f"Game weather complete: {len(gw)}/{len(games)} games", flush=True)
    return gw


def main():
    games = json.loads((ROOT / "src/data/history.json").read_text())
    gv = json.loads((DATA_DIR / "game_venues.json").read_text())
    vd = json.loads((DATA_DIR / "venue_details.json").read_text())
    tv = json.loads((DATA_DIR / "team_venues.json").read_text())
    geo = json.loads((DATA_DIR / "geocoded_locations.json").read_text())

    fetch_team_climatology(tv, geo)
    fetch_game_weather(games, gv, vd, geo)


if __name__ == "__main__":
    main()
