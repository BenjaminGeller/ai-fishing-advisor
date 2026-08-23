"""Tides and currents via NOAA CO-OPS (free, no API key).

Station discovery uses the CO-OPS metadata API: we find the nearest tide-prediction /
current-prediction station to the requested point and cache the station lists in-process
for 24h (they change rarely and the payload is large).
"""

import time
from datetime import date
from math import asin, cos, radians, sin, sqrt

import httpx

from ..schemas import CurrentEvent, CurrentsReport, StationInfo, TideEvent, TideReport

STATIONS_URL = "https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations.json"
DATA_URL = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"

_STATION_CACHE_TTL_S = 24 * 3600
_station_cache: dict[str, tuple[float, list[dict]]] = {}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    rlat1, rlon1, rlat2, rlon2 = map(radians, (lat1, lon1, lat2, lon2))
    a = sin((rlat2 - rlat1) / 2) ** 2 + cos(rlat1) * cos(rlat2) * sin((rlon2 - rlon1) / 2) ** 2
    return 2 * 6371.0 * asin(sqrt(a))


async def _station_list(station_type: str, timeout_s: float) -> list[dict]:
    cached = _station_cache.get(station_type)
    if cached and time.monotonic() - cached[0] < _STATION_CACHE_TTL_S:
        return cached[1]
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        resp = await client.get(STATIONS_URL, params={"type": station_type})
        resp.raise_for_status()
        stations = resp.json().get("stations", [])
    _station_cache[station_type] = (time.monotonic(), stations)
    return stations


async def nearest_station(
    lat: float, lon: float, station_type: str, timeout_s: float = 15.0
) -> StationInfo | None:
    """Nearest station of the given type ("tidepredictions" or "currentpredictions")."""
    best: StationInfo | None = None
    for s in await _station_list(station_type, timeout_s):
        s_lat, s_lon = s.get("lat"), s.get("lng")
        if s_lat is None or s_lon is None:
            continue
        dist = haversine_km(lat, lon, s_lat, s_lon)
        if best is None or dist < best.distance_km:
            best = StationInfo(
                id=str(s.get("id")),
                name=s.get("name") or "",
                lat=s_lat,
                lon=s_lon,
                distance_km=round(dist, 1),
            )
    return best


def _base_params(station_id: str, day: date) -> dict:
    d = day.strftime("%Y%m%d")
    return {
        "station": station_id,
        "begin_date": d,
        "end_date": d,
        "time_zone": "lst_ldt",  # station-local time incl. DST — what an angler on-site sees
        "units": "english",
        "format": "json",
    }


async def fetch_tides(station: StationInfo, day: date, timeout_s: float = 15.0) -> TideReport:
    """High/low tide predictions for the given day (station-local time, feet MLLW)."""
    params = _base_params(station.id, day) | {
        "product": "predictions",
        "datum": "MLLW",
        "interval": "hilo",
    }
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        resp = await client.get(DATA_URL, params=params)
        resp.raise_for_status()
        data = resp.json()
    if "error" in data:
        raise RuntimeError(f"NOAA tides error: {data['error'].get('message', 'unknown')}")
    events = [
        TideEvent(time=p["t"], type=p["type"], height_ft=float(p["v"]))
        for p in data.get("predictions", [])
    ]
    return TideReport(station=station, events=events)


def _current_type(velocity_kn: float, raw_type: str | None) -> str:
    if raw_type:
        return {"flood": "flood", "ebb": "ebb", "slack": "slack"}.get(raw_type.lower(), raw_type)
    if abs(velocity_kn) < 0.1:
        return "slack"
    return "flood" if velocity_kn > 0 else "ebb"


async def fetch_currents(station: StationInfo, day: date, timeout_s: float = 15.0) -> CurrentsReport:
    """Max flood/ebb and slack current predictions (station-local time, knots)."""
    params = _base_params(station.id, day) | {
        "product": "currents_predictions",
        "interval": "MAX_SLACK",
    }
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        resp = await client.get(DATA_URL, params=params)
        resp.raise_for_status()
        data = resp.json()
    if "error" in data:
        raise RuntimeError(f"NOAA currents error: {data['error'].get('message', 'unknown')}")
    raw = data.get("current_predictions", {}).get("cp", [])
    events = []
    for p in raw:
        velocity = float(p.get("Velocity_kn", p.get("Speed", 0.0)) or 0.0)
        events.append(
            CurrentEvent(
                time=p.get("Time", ""),
                type=_current_type(velocity, p.get("Type")),
                velocity_kn=velocity,
            )
        )
    return CurrentsReport(station=station, events=events)
