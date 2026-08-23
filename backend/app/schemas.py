from datetime import date, datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Conditions
# ---------------------------------------------------------------------------


class TideEvent(BaseModel):
    time: str  # station-local time, "YYYY-MM-DD HH:MM"
    type: Literal["H", "L"]
    height_ft: float


class CurrentEvent(BaseModel):
    time: str
    type: str  # "flood", "ebb", "slack"
    velocity_kn: float


class StationInfo(BaseModel):
    id: str
    name: str
    lat: float
    lon: float
    distance_km: float


class TideReport(BaseModel):
    station: StationInfo
    events: list[TideEvent]


class CurrentsReport(BaseModel):
    station: StationInfo
    events: list[CurrentEvent]


class HourlyWeather(BaseModel):
    time: str  # local ISO hour
    temp_f: Optional[float] = None
    wind_mph: Optional[float] = None
    wind_gust_mph: Optional[float] = None
    wind_dir_deg: Optional[float] = None
    cloud_cover_pct: Optional[float] = None
    precip_prob_pct: Optional[float] = None
    pressure_msl_hpa: Optional[float] = None


class WeatherReport(BaseModel):
    timezone: str
    utc_offset_hours: float
    sunrise: str
    sunset: str
    temp_max_f: Optional[float] = None
    temp_min_f: Optional[float] = None
    hourly: list[HourlyWeather]


class SolunarPeriod(BaseModel):
    start: str  # local "HH:MM"
    end: str
    kind: Literal["major", "minor"]
    trigger: str  # e.g. "moon overhead", "moonrise"


class SolunarReport(BaseModel):
    moon_phase: str
    moon_illumination: float = Field(ge=0.0, le=1.0)
    day_rating: int = Field(ge=1, le=5)
    periods: list[SolunarPeriod]


class ConditionsReport(BaseModel):
    lat: float
    lon: float
    date: date
    weather: Optional[WeatherReport] = None
    tides: Optional[TideReport] = None
    currents: Optional[CurrentsReport] = None
    solunar: Optional[SolunarReport] = None
    # Human-readable notes about sections that are unavailable and why.
    notes: list[str] = []


# ---------------------------------------------------------------------------
# AI advisor
# ---------------------------------------------------------------------------


class AdviceRequest(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    location_name: Optional[str] = Field(default=None, max_length=200)
    date: date
    target_species: Optional[str] = Field(default=None, max_length=120)
    kid_mode: bool = False
    # Client may pass conditions it already fetched to skip re-fetching them.
    conditions: Optional[ConditionsReport] = None


class LikelySpecies(BaseModel):
    name: str
    confidence: Literal["high", "medium", "low"]
    why: str


class Recommendation(BaseModel):
    kind: Literal["lure", "bait", "rig"]
    name: str
    details: str  # size/color/rigging specifics
    why: str


class TimeWindow(BaseModel):
    start: str  # local "HH:MM"
    end: str
    reason: str


class AdviceOutput(BaseModel):
    """Structured output schema the model must produce."""

    likely_species: list[LikelySpecies]
    recommendations: list[Recommendation]
    best_windows: list[TimeWindow]
    where_to_cast: str
    day_rating: int = Field(ge=1, le=10)
    rationale: str


class AdviceResponse(BaseModel):
    advice: AdviceOutput
    conditions: ConditionsReport
    model: str


# ---------------------------------------------------------------------------
# Catch log
# ---------------------------------------------------------------------------


class CatchCreate(BaseModel):
    species: str = Field(min_length=1, max_length=120)
    length_in: Optional[float] = Field(default=None, ge=0, le=400)
    weight_lb: Optional[float] = Field(default=None, ge=0, le=5000)
    photo_ref: Optional[str] = Field(default=None, max_length=512)
    location_name: Optional[str] = Field(default=None, max_length=200)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)
    caught_at: Optional[datetime] = None
    bait: Optional[str] = Field(default=None, max_length=200)
    notes: Optional[str] = Field(default=None, max_length=4000)
    # Auto-capture a conditions snapshot server-side when lat/lon are present.
    capture_conditions: bool = False


class CatchUpdate(BaseModel):
    species: Optional[str] = Field(default=None, min_length=1, max_length=120)
    length_in: Optional[float] = Field(default=None, ge=0, le=400)
    weight_lb: Optional[float] = Field(default=None, ge=0, le=5000)
    photo_ref: Optional[str] = Field(default=None, max_length=512)
    location_name: Optional[str] = Field(default=None, max_length=200)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)
    caught_at: Optional[datetime] = None
    bait: Optional[str] = Field(default=None, max_length=200)
    notes: Optional[str] = Field(default=None, max_length=4000)


class CatchRead(BaseModel):
    id: int
    species: str
    length_in: Optional[float]
    weight_lb: Optional[float]
    photo_ref: Optional[str]
    location_name: Optional[str]
    lat: Optional[float]
    lon: Optional[float]
    caught_at: datetime
    bait: Optional[str]
    notes: Optional[str]
    conditions: Optional[dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime
