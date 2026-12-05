"""Rainfall lookup for a location.

Order of preference:
  1. A value typed in by the user (annual_override).
  2. Daily rainfall history for the point from Open-Meteo's archive API
     (free, no key). Gives annual mean, monthly pattern, rain days and the
     maximum daily rainfall.
  3. An offline table of major cities (indicative values only).

Set RTRWH_ONLINE=0 to skip the online source (used in tests and offline demos).
"""
from __future__ import annotations

import json
import math
import os
from datetime import date
from pathlib import Path

import httpx

OPEN_METEO_URL = "https://archive-api.open-meteo.com/v1/archive"
TABLE_PATH = Path(__file__).parent / "data" / "city_rainfall.json"
RAIN_DAY_MM = 2.5
_cache: dict[tuple[float, float], dict] = {}


class RainfallUnavailable(Exception):
    pass


def _table() -> dict:
    with open(TABLE_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(a))


def nearest_city(lat: float, lon: float, max_km: float = 150.0) -> tuple[dict, float] | None:
    best = None
    for c in _table()["cities"]:
        km = haversine_km(lat, lon, c["lat"], c["lon"])
        if best is None or km < best[1]:
            best = (c, km)
    return best if best and best[1] <= max_km else None


def from_table(lat: float, lon: float, max_km: float = 150.0) -> dict:
    hit = nearest_city(lat, lon, max_km)
    if hit is None:
        raise RainfallUnavailable("No city in the offline table is within %d km of this location." % max_km)
    city, km = hit
    profile = _table()["profiles"][city["profile"]]
    s = sum(profile)
    monthly = [city["annual_mm"] * x / s for x in profile]
    return {
        "annual_mm": float(city["annual_mm"]), "monthly_mm": monthly, "rain_days": city["rain_days"],
        "max_daily_mm": None, "source": f"Offline table: {city['name']} ({km:.0f} km away)",
        "source_note": "Indicative long-period value for the nearest city, with an assumed monthly pattern. "
                       "Replace with IMD station data for a real design.",
    }


def summarise_daily(times: list[str], values: list) -> dict:
    """Turn a daily precipitation series into annual / monthly / rain-day / max-day statistics."""
    years: set[int] = set()
    monthly = [0.0] * 12
    total = 0.0
    rain_days = 0
    max_daily = 0.0
    for t, v in zip(times, values):
        if v is None:
            continue
        y, m = int(t[0:4]), int(t[5:7])
        years.add(y)
        monthly[m - 1] += v
        total += v
        if v >= RAIN_DAY_MM:
            rain_days += 1
        max_daily = max(max_daily, v)
    n = len(years)
    if n == 0:
        raise RainfallUnavailable("The rainfall service returned no data for this point.")
    return {
        "annual_mm": total / n, "monthly_mm": [x / n for x in monthly],
        "rain_days": round(rain_days / n), "max_daily_mm": round(max_daily, 1), "years": n,
    }


def fetch_open_meteo(lat: float, lon: float, years: int = 20) -> dict:
    end_year = date.today().year - 1
    start_year = end_year - years + 1
    params = {
        "latitude": round(lat, 4), "longitude": round(lon, 4),
        "start_date": f"{start_year}-01-01", "end_date": f"{end_year}-12-31",
        "daily": "precipitation_sum", "timezone": "auto",
    }
    try:
        resp = httpx.get(OPEN_METEO_URL, params=params, timeout=25)
        resp.raise_for_status()
        daily = resp.json()["daily"]
        stats = summarise_daily(daily["time"], daily["precipitation_sum"])
    except RainfallUnavailable:
        raise
    except Exception as exc:  # network, HTTP or JSON problems all mean "try the fallback"
        raise RainfallUnavailable(f"Online rainfall service not reachable ({type(exc).__name__}).") from exc
    stats["source"] = f"Open-Meteo daily archive, mean of {stats['years']} years ({start_year}-{end_year})"
    stats["source_note"] = ("Reanalysis grid data (roughly 10 km). It can understate local extreme storms; "
                            "compare with IMD station records before a real design.")
    return stats


def _online_enabled() -> bool:
    return os.environ.get("RTRWH_ONLINE", "1") != "0"


def get_rainfall(lat: float | None, lon: float | None, annual_override: float | None = None,
                 profile: str = "deccan_monsoon") -> dict:
    """Resolve rainfall for the assessment. Raises RainfallUnavailable if nothing works."""
    if lat is None or lon is None:
        if annual_override is None:
            raise RainfallUnavailable("Give a location or type in the annual rainfall.")
        shape = _table()["profiles"].get(profile) or _table()["profiles"]["deccan_monsoon"]
        s = sum(shape)
        return {"annual_mm": float(annual_override), "monthly_mm": [annual_override * x / s for x in shape],
                "rain_days": None, "max_daily_mm": None, "source": "Typed in by the user",
                "source_note": f"Monthly pattern assumed ({profile})."}

    key = (round(lat, 2), round(lon, 2))
    base = None
    if key in _cache:
        base = _cache[key]
    else:
        if _online_enabled():
            try:
                base = fetch_open_meteo(lat, lon)
            except RainfallUnavailable:
                base = None
        if base is None:
            try:
                base = from_table(lat, lon)
            except RainfallUnavailable:
                base = None
        if base is not None:
            _cache[key] = base

    if annual_override is not None:
        if base is not None:
            scale = annual_override / base["annual_mm"]
            out = dict(base)
            out["annual_mm"] = float(annual_override)
            out["monthly_mm"] = [m * scale for m in base["monthly_mm"]]
            out["max_daily_mm"] = None
            out["source"] = "Typed in by the user"
            out["source_note"] = "Monthly pattern taken from: " + base["source"]
            return out
        return get_rainfall(None, None, annual_override, profile)
    if base is None:
        raise RainfallUnavailable("Rainfall data could not be found for this location. Type the annual rainfall in manually.")
    return base
