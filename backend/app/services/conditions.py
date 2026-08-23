"""Aggregates weather (Open-Meteo), tides/currents (NOAA CO-OPS), and solunar (local).

Each section is best-effort: an upstream failure drops that section and adds a note,
rather than failing the whole report — on the water, partial data beats no data.
"""

import asyncio
import logging
from datetime import date

from ..config import Settings
from ..schemas import ConditionsReport
from . import noaa, openmeteo, solunar

logger = logging.getLogger(__name__)


async def get_conditions(lat: float, lon: float, day: date, settings: Settings) -> ConditionsReport:
    report = ConditionsReport(lat=lat, lon=lon, date=day)
    timeout = settings.external_timeout_s

    weather_task = openmeteo.fetch_weather(lat, lon, day, timeout)
    tide_station_task = noaa.nearest_station(lat, lon, "tidepredictions", timeout)
    current_station_task = noaa.nearest_station(lat, lon, "currentpredictions", timeout)
    weather, tide_station, current_station = await asyncio.gather(
        weather_task, tide_station_task, current_station_task, return_exceptions=True
    )

    if isinstance(weather, BaseException):
        logger.warning("Open-Meteo fetch failed: %s", weather)
        report.notes.append("Weather unavailable (Open-Meteo request failed).")
        utc_offset = round(lon / 15.0)  # rough longitude-based fallback for solunar
    else:
        report.weather = weather
        utc_offset = weather.utc_offset_hours

    # Solunar is pure local math; only the timezone offset comes from the weather call.
    report.solunar = solunar.compute_solunar(day, lat, lon, utc_offset)

    async def load_tides():
        if isinstance(tide_station, BaseException) or tide_station is None:
            report.notes.append("Tide data unavailable (no NOAA station found).")
            return
        if tide_station.distance_km > settings.noaa_max_station_km:
            report.notes.append(
                f"Tide data omitted: nearest NOAA station ({tide_station.name}) is "
                f"{tide_station.distance_km:.0f} km away — likely a freshwater spot."
            )
            return
        try:
            report.tides = await noaa.fetch_tides(tide_station, day, timeout)
        except Exception as exc:
            logger.warning("NOAA tides fetch failed: %s", exc)
            report.notes.append("Tide data unavailable (NOAA request failed).")

    async def load_currents():
        if isinstance(current_station, BaseException) or current_station is None:
            report.notes.append("Current data unavailable (no NOAA station found).")
            return
        if current_station.distance_km > settings.noaa_max_station_km:
            report.notes.append("Current data omitted: nearest NOAA current station too far.")
            return
        try:
            report.currents = await noaa.fetch_currents(current_station, day, timeout)
        except Exception as exc:
            logger.warning("NOAA currents fetch failed: %s", exc)
            report.notes.append("Current data unavailable (NOAA request failed).")

    await asyncio.gather(load_tides(), load_currents())
    return report
