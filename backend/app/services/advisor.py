"""AI fishing advisor — Claude call lives server-side only.

Ports the Streamlit app.py prompt (expert-guide persona, kid mode, lure/bait picks,
where-to-cast, 1-10 day rating) and upgrades it: real fetched conditions instead of
user-typed weather, structured JSON output instead of free-form markdown, and explicit
best-time-window reasoning from tides/solunar/weather.
"""

from datetime import date

from anthropic import AsyncAnthropic

from ..config import Settings
from ..schemas import AdviceOutput, ConditionsReport


class AdvisorError(Exception):
    pass


def get_anthropic_client(settings: Settings) -> AsyncAnthropic:
    if not settings.anthropic_api_key:
        raise AdvisorError("ANTHROPIC_API_KEY is not configured")
    return AsyncAnthropic(api_key=settings.anthropic_api_key)


SYSTEM_PROMPT = (
    "You are an expert fishing guide with deep knowledge of freshwater and saltwater "
    "species, seasonal patterns, and how weather, tides, and solunar periods drive "
    "feeding behavior. You give practical, specific, actionable advice for a single "
    "day of fishing at a specific spot. Ground every claim in the conditions provided; "
    "when data is missing, say what you assumed. Never invent tide or weather numbers."
)

KID_MODE_STYLE = (
    "The angler is a child aged 6-10 fishing with a parent. Use very simple language, "
    "fun comparisons and analogies, and keep it exciting! Keep recommendations safe "
    "and easy (no heavy gear, no wading)."
)
ADULT_STYLE = "Be specific and technical where helpful (line weight, retrieve speed, depth)."


def _summarize_hourly(conditions: ConditionsReport) -> str:
    if not conditions.weather or not conditions.weather.hourly:
        return "  (no hourly weather available)"
    lines = []
    for h in conditions.weather.hourly[::3]:  # every 3 hours keeps the prompt compact
        lines.append(
            f"  {h.time}: {_fmt(h.temp_f, '°F')}, wind {_fmt(h.wind_mph, ' mph')} "
            f"(gusts {_fmt(h.wind_gust_mph, ' mph')}) from {_fmt(h.wind_dir_deg, '°')}, "
            f"clouds {_fmt(h.cloud_cover_pct, '%')}, precip chance {_fmt(h.precip_prob_pct, '%')}, "
            f"pressure {_fmt(h.pressure_msl_hpa, ' hPa')}"
        )
    return "\n".join(lines)


def _fmt(value, unit: str) -> str:
    return f"{value:g}{unit}" if value is not None else "?"


def build_conditions_block(conditions: ConditionsReport) -> str:
    parts = []
    if conditions.weather:
        w = conditions.weather
        parts.append(
            f"Weather ({w.timezone}): high {_fmt(w.temp_max_f, '°F')}, low {_fmt(w.temp_min_f, '°F')}, "
            f"sunrise {w.sunrise}, sunset {w.sunset}\nHourly:\n{_summarize_hourly(conditions)}"
        )
    if conditions.tides:
        events = "; ".join(
            f"{'High' if e.type == 'H' else 'Low'} {e.time} ({e.height_ft:g} ft)"
            for e in conditions.tides.events
        )
        parts.append(f"Tides ({conditions.tides.station.name}): {events}")
    if conditions.currents:
        events = "; ".join(
            f"{e.type} {e.time} ({e.velocity_kn:g} kn)" for e in conditions.currents.events
        )
        parts.append(f"Currents ({conditions.currents.station.name}): {events}")
    if conditions.solunar:
        s = conditions.solunar
        periods = "; ".join(f"{p.kind} {p.start}-{p.end} ({p.trigger})" for p in s.periods)
        parts.append(
            f"Solunar: {s.moon_phase} ({s.moon_illumination:.0%} lit), "
            f"activity rating {s.day_rating}/5, feeding periods: {periods}"
        )
    for note in conditions.notes:
        parts.append(f"Note: {note}")
    return "\n\n".join(parts) if parts else "(no condition data available)"


def build_user_prompt(
    location_name: str | None,
    lat: float,
    lon: float,
    day: date,
    conditions: ConditionsReport,
    target_species: str | None,
    kid_mode: bool,
) -> str:
    location = location_name or f"coordinates {lat:.4f}, {lon:.4f}"
    return f"""Plan a day of fishing.

Location: {location} (lat {lat:.4f}, lon {lon:.4f})
Date: {day.isoformat()}
Target fish: {target_species or 'Any — recommend what is most likely to bite'}

Conditions:
{build_conditions_block(conditions)}

Provide:
1. likely_species — the best fish to target today given these conditions, most likely first
2. recommendations — top 3-5 lures/baits/rigs with size/color/rigging details and why each fits
3. best_windows — the best time windows today, combining tides/currents, solunar periods, and light/weather
4. where_to_cast — structure, depth, shore vs boat
5. day_rating — is today a good fishing day? 1-10
6. rationale — a short overall strategy explanation for these exact conditions

{KID_MODE_STYLE if kid_mode else ADULT_STYLE}"""


async def generate_advice(
    location_name: str | None,
    lat: float,
    lon: float,
    day: date,
    conditions: ConditionsReport,
    target_species: str | None,
    kid_mode: bool,
    settings: Settings,
) -> AdviceOutput:
    client = get_anthropic_client(settings)
    prompt = build_user_prompt(location_name, lat, lon, day, conditions, target_species, kid_mode)
    response = await client.messages.parse(
        model=settings.anthropic_model,
        max_tokens=settings.advisor_max_tokens,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
        output_format=AdviceOutput,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise AdvisorError("The model declined to produce advice for this request")
    return response.parsed_output
