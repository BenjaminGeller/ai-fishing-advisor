"""Weather/wind via Open-Meteo (free, no API key)."""

from datetime import date

import httpx

from ..schemas import HourlyWeather, WeatherReport

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

_HOURLY_VARS = [
    "temperature_2m",
    "wind_speed_10m",
    "wind_gusts_10m",
    "wind_direction_10m",
    "cloud_cover",
    "precipitation_probability",
    "pressure_msl",
]


async def fetch_weather(lat: float, lon: float, day: date, timeout_s: float = 15.0) -> WeatherReport:
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": ",".join(_HOURLY_VARS),
        "daily": "sunrise,sunset,temperature_2m_max,temperature_2m_min",
        "temperature_unit": "fahrenheit",
        "wind_speed_unit": "mph",
        "timezone": "auto",
        "start_date": day.isoformat(),
        "end_date": day.isoformat(),
    }
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        resp = await client.get(FORECAST_URL, params=params)
        resp.raise_for_status()
        data = resp.json()

    hourly = data.get("hourly", {})
    times = hourly.get("time", [])

    def col(name: str, i: int):
        values = hourly.get(name)
        return values[i] if values and i < len(values) else None

    daily = data.get("daily", {})

    def daily_val(name: str):
        values = daily.get(name)
        return values[0] if values else None

    return WeatherReport(
        timezone=data.get("timezone", "UTC"),
        utc_offset_hours=data.get("utc_offset_seconds", 0) / 3600.0,
        sunrise=daily_val("sunrise") or "",
        sunset=daily_val("sunset") or "",
        temp_max_f=daily_val("temperature_2m_max"),
        temp_min_f=daily_val("temperature_2m_min"),
        hourly=[
            HourlyWeather(
                time=t,
                temp_f=col("temperature_2m", i),
                wind_mph=col("wind_speed_10m", i),
                wind_gust_mph=col("wind_gusts_10m", i),
                wind_dir_deg=col("wind_direction_10m", i),
                cloud_cover_pct=col("cloud_cover", i),
                precip_prob_pct=col("precipitation_probability", i),
                pressure_msl_hpa=col("pressure_msl", i),
            )
            for i, t in enumerate(times)
        ],
    )
