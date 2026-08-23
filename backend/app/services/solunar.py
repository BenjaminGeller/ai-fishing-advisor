"""Solunar periods computed locally — no external API.

Uses low-precision lunar/solar position formulas (suncalc-style, good to a fraction of
a degree — minutes-level timing, plenty for feeding-window estimates):

- major periods: ~2h centered on lunar transits (moon overhead and moon underfoot)
- minor periods: ~1h centered on moonrise and moonset
- day rating: proximity of the moon phase to new/full (peak feeding days)
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from math import asin, atan2, cos, degrees, pi, radians, sin

from ..schemas import SolunarPeriod, SolunarReport

_OBLIQUITY = radians(23.4397)
_J2000 = datetime(2000, 1, 1, 12, 0, 0, tzinfo=timezone.utc)


def _days_since_j2000(t: datetime) -> float:
    return (t - _J2000).total_seconds() / 86400.0


def _moon_ecliptic(d: float) -> tuple[float, float]:
    """Geocentric ecliptic longitude and latitude of the moon (radians)."""
    L = radians(218.316 + 13.176396 * d)  # mean longitude
    M = radians(134.963 + 13.064993 * d)  # mean anomaly
    F = radians(93.272 + 13.229350 * d)  # argument of latitude
    lon = L + radians(6.289) * sin(M)
    lat = radians(5.128) * sin(F)
    return lon, lat


def _sun_ecliptic_longitude(d: float) -> float:
    M = radians(357.529 + 0.98560028 * d)
    return radians(280.459 + 0.98564736 * d) + radians(1.915) * sin(M) + radians(0.020) * sin(2 * M)


def _equatorial(lon: float, lat: float) -> tuple[float, float]:
    ra = atan2(sin(lon) * cos(_OBLIQUITY) - (sin(lat) / cos(lat)) * sin(_OBLIQUITY), cos(lon))
    dec = asin(sin(lat) * cos(_OBLIQUITY) + cos(lat) * sin(_OBLIQUITY) * sin(lon))
    return ra, dec


def _moon_altitude(t: datetime, lat_deg: float, lon_deg: float) -> float:
    """Moon altitude above the horizon in degrees at UTC time t."""
    d = _days_since_j2000(t)
    elon, elat = _moon_ecliptic(d)
    ra, dec = _equatorial(elon, elat)
    gmst = radians((280.16 + 360.9856235 * d) % 360.0)
    h = gmst + radians(lon_deg) - ra  # local hour angle
    phi = radians(lat_deg)
    alt = asin(sin(phi) * sin(dec) + cos(phi) * cos(dec) * cos(h))
    return degrees(alt)


def moon_illumination(t: datetime) -> float:
    """Illuminated fraction of the moon's disk, 0 (new) .. 1 (full)."""
    d = _days_since_j2000(t)
    mlon, _ = _moon_ecliptic(d)
    slon = _sun_ecliptic_longitude(d)
    elongation = (mlon - slon) % (2 * pi)
    return (1 - cos(elongation)) / 2


def _phase_angle_deg(t: datetime) -> float:
    """Sun-moon elongation in degrees: 0 = new moon, 180 = full moon."""
    d = _days_since_j2000(t)
    mlon, _ = _moon_ecliptic(d)
    slon = _sun_ecliptic_longitude(d)
    return degrees((mlon - slon) % (2 * pi))


def _phase_name(angle: float) -> str:
    names = [
        "New Moon", "Waxing Crescent", "First Quarter", "Waxing Gibbous",
        "Full Moon", "Waning Gibbous", "Last Quarter", "Waning Crescent",
    ]
    # 45° sectors centered on the cardinal phases
    idx = int(((angle + 22.5) % 360) // 45)
    return names[idx]


def _day_rating(angle: float) -> int:
    """1-5: best fishing near new (0°) and full (180°) moons."""
    dist = min(angle % 180, 180 - (angle % 180))  # degrees to nearest new/full
    if dist < 12:
        return 5
    if dist < 30:
        return 4
    if dist < 55:
        return 3
    if dist < 75:
        return 2
    return 1


@dataclass
class _Event:
    time: datetime  # UTC
    kind: str  # "upper_transit", "lower_transit", "rise", "set"


def _scan_events(day_start_utc: datetime, lat: float, lon: float) -> list[_Event]:
    """Sample moon altitude over the local day; find transits and rise/set crossings."""
    step = timedelta(minutes=2)
    n = int(timedelta(days=1) / step)
    times = [day_start_utc + i * step for i in range(n + 1)]
    alts = [_moon_altitude(t, lat, lon) for t in times]

    events: list[_Event] = []
    for i in range(1, n):
        prev_alt, alt, next_alt = alts[i - 1], alts[i], alts[i + 1]
        if alt >= prev_alt and alt > next_alt:
            events.append(_Event(times[i], "upper_transit"))
        elif alt <= prev_alt and alt < next_alt:
            events.append(_Event(times[i], "lower_transit"))
        # Horizon crossings, linearly interpolated within the step
        if prev_alt < 0 <= alt:
            frac = -prev_alt / (alt - prev_alt)
            events.append(_Event(times[i - 1] + frac * step, "rise"))
        elif prev_alt >= 0 > alt:
            frac = prev_alt / (prev_alt - alt)
            events.append(_Event(times[i - 1] + frac * step, "set"))
    events.sort(key=lambda e: e.time)
    return events


_TRIGGER_LABEL = {
    "upper_transit": "moon overhead",
    "lower_transit": "moon underfoot",
    "rise": "moonrise",
    "set": "moonset",
}


def compute_solunar(day: date, lat: float, lon: float, utc_offset_hours: float) -> SolunarReport:
    tz = timezone(timedelta(hours=utc_offset_hours))
    day_start_local = datetime(day.year, day.month, day.day, tzinfo=tz)
    day_start_utc = day_start_local.astimezone(timezone.utc)

    periods: list[SolunarPeriod] = []
    for ev in _scan_events(day_start_utc, lat, lon):
        if ev.kind in ("upper_transit", "lower_transit"):
            kind, half = "major", timedelta(hours=1)
        else:
            kind, half = "minor", timedelta(minutes=30)
        start_local = (ev.time - half).astimezone(tz)
        end_local = (ev.time + half).astimezone(tz)
        periods.append(
            SolunarPeriod(
                start=start_local.strftime("%H:%M"),
                end=end_local.strftime("%H:%M"),
                kind=kind,
                trigger=_TRIGGER_LABEL[ev.kind],
            )
        )

    noon_utc = day_start_utc + timedelta(hours=12)
    angle = _phase_angle_deg(noon_utc)
    return SolunarReport(
        moon_phase=_phase_name(angle),
        moon_illumination=round(moon_illumination(noon_utc), 3),
        day_rating=_day_rating(angle),
        periods=periods,
    )
