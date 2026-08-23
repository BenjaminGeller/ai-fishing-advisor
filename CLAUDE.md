# AI Fishing Advisor

Productizing a Streamlit prototype (`app.py`) into a native mobile product.

## Architecture

```
Expo (React Native) thin client  ←→  FastAPI backend (backend/)  ←→  external services
        milestone 2                       milestone 1                 NOAA CO-OPS (tides/currents)
                                                                      Open-Meteo (weather/wind)
                                                                      Anthropic API (advisor)
```

- **All AI/LLM calls are server-side.** The mobile client never holds an Anthropic key.
- `app.py` (Streamlit) is the legacy prototype — kept as the **functional/UX reference**
  for milestone 2, not maintained as a product surface.
- **Auth:** anonymous device ID. The client generates a stable random ID (UUID-style,
  8–128 chars of `[A-Za-z0-9_-]`) on first launch and sends it as `X-Device-ID` on every
  request. Catch logs and rate limits are scoped to it. No accounts in v1.
- **Storage:** SQLite via SQLAlchemy 2.0 (`DATABASE_URL`). Tables auto-created at
  startup; introduce Alembic when the schema outgrows this.
- **Secrets:** env vars only (`backend/.env.example`). Never commit `.env`.
  History was audited at M1 start: no secrets ever committed.

## Backend layout (`backend/`)

- `app/main.py` — FastAPI factory; `app/config.py` — pydantic-settings env config
- `app/services/` — `noaa.py`, `openmeteo.py`, `solunar.py`, `conditions.py`
  (aggregator), `advisor.py` (Claude call + prompt)
- `app/routers/` — `/v1/conditions`, `/v1/advice`, `/v1/catches` CRUD
- `tests/` — pytest; external HTTP mocked with respx, Anthropic client monkeypatched

Run: `cd backend && pip install -r requirements-dev.txt && uvicorn app.main:app --reload`
Test: `cd backend && python -m pytest`

## Key decisions (milestone 1)

- **Solunar is computed locally** (low-precision lunar ephemeris in
  `services/solunar.py`, suncalc-style) — no third-party solunar API, no key, no rate
  limit. Accuracy is minutes-level, plenty for feeding windows. Validated in tests
  against 2026 eclipse dates (guaranteed new/full moons).
- **Conditions aggregation is best-effort per section.** An upstream outage drops that
  section and appends a human-readable entry to `notes` instead of failing the request —
  on the water, partial data beats no data. Solunar never fails (pure math).
- **NOAA station discovery:** nearest station from the CO-OPS metadata API, cached
  in-process 24h. If the nearest station is > `NOAA_MAX_STATION_KM` (default 50 km)
  away, tide/current sections are omitted with a note — that's how freshwater spots are
  detected (no explicit fresh/salt classification in v1).
- **Advisor output is structured JSON** (`client.messages.parse` + Pydantic
  `AdviceOutput`): likely species, lure/bait/rig recommendations, best time windows,
  where to cast, 1–10 day rating, rationale. The mobile UI renders typed sections, not
  markdown. Kid mode (from the prototype) is preserved as a prompt-style toggle.
- **Rate limiting from day one:** per-device daily quota on `/v1/advice`
  (`ADVISOR_DAILY_LIMIT`, default 20/day), stored in SQLite, resets at UTC midnight,
  429 + `Retry-After`. Quota is consumed before the model call.
- **Catch log** stores a `photo_ref` string (device-local URI for now; server-side photo
  upload/storage is a later milestone) and can snapshot conditions server-side at log
  time (`capture_conditions: true`) so patterns analysis has real data later.
- **Model:** `ANTHROPIC_MODEL` env var, default `claude-opus-5`.

## v1 scope

In scope: spot conditions (tide/currents, weather/wind, solunar), AI advisor,
catch log CRUD, anonymous device identity, per-device AI rate limiting.

**Out of scope for v1:** offline maps, social features, photo species ID
(prototype tab 2 — needs image upload; revisit post-v1), payments.

## Milestone 2 — mobile client (Expo / React Native)

Screens follow the prototype's three tabs, minus the fish identifier:

1. **Advisor** (home): pick spot + date → conditions summary + structured advice
   (species, lures/baits, time windows, where to cast, day rating). Kid mode toggle.
2. **Conditions**: tide curve/events, wind & weather by hour, solunar windows.
3. **Log**: list + add catch (species, length/weight, photo, auto-captured
   location/conditions).

Design principles — this app is used outdoors, on boats and banks:

- **One-handed use**: primary actions reachable with a thumb; bottom navigation;
  no interactions that require two hands or precision.
- **Bright-sunlight readability**: high contrast text, avoid low-contrast grays;
  test in light theme at max brightness.
- **High contrast + large type** for glanceability with wet hands and polarized
  sunglasses.
- **Large touch targets**: minimum ~48dp; oversized buttons for the core loop
  (get advice, log catch).

## Conventions

- Python 3.11+, FastAPI, SQLAlchemy 2.0 typed (`Mapped[...]`) models.
- External HTTP via `httpx.AsyncClient`; tests mock it with `respx` — tests must never
  hit real networks.
- API is versioned under `/v1/`.
- Anthropic SDK 1.x (`AsyncAnthropic`); structured output via `messages.parse`.
