import respx
from httpx import Response

from app.services import noaa, openmeteo

# Test point: mouth of the Chesapeake Bay, ~0.5 km from the mocked NOAA station.
LAT, LON = 36.95, -76.33
DATE = "2026-08-12"

OPEN_METEO_PAYLOAD = {
    "timezone": "America/New_York",
    "utc_offset_seconds": -14400,
    "hourly": {
        "time": [f"{DATE}T{h:02d}:00" for h in range(24)],
        "temperature_2m": [75.0 + h % 10 for h in range(24)],
        "wind_speed_10m": [8.0] * 24,
        "wind_gusts_10m": [14.0] * 24,
        "wind_direction_10m": [180.0] * 24,
        "cloud_cover": [40.0] * 24,
        "precipitation_probability": [10.0] * 24,
        "pressure_msl": [1015.0] * 24,
    },
    "daily": {
        "time": [DATE],
        "sunrise": [f"{DATE}T06:14"],
        "sunset": [f"{DATE}T20:03"],
        "temperature_2m_max": [88.0],
        "temperature_2m_min": [71.0],
    },
}

TIDE_STATIONS_PAYLOAD = {
    "stations": [
        {"id": "8638610", "name": "Sewells Point", "lat": 36.9467, "lng": -76.3300},
        {"id": "9414290", "name": "San Francisco", "lat": 37.8063, "lng": -122.4659},
    ]
}

CURRENT_STATIONS_PAYLOAD = {
    "stations": [
        {"id": "cb0102", "name": "Chesapeake Channel", "lat": 36.9594, "lng": -76.0128},
        {"id": "sfb1201", "name": "SF Bay Entrance", "lat": 37.8100, "lng": -122.5000},
    ]
}

TIDE_PREDICTIONS_PAYLOAD = {
    "predictions": [
        {"t": f"{DATE} 04:12", "v": "2.61", "type": "H"},
        {"t": f"{DATE} 10:38", "v": "0.31", "type": "L"},
        {"t": f"{DATE} 16:47", "v": "2.84", "type": "H"},
        {"t": f"{DATE} 23:05", "v": "0.18", "type": "L"},
    ]
}

CURRENT_PREDICTIONS_PAYLOAD = {
    "current_predictions": {
        "cp": [
            {"Time": f"{DATE} 03:30", "Velocity_kn": 1.4, "Type": "flood"},
            {"Time": f"{DATE} 06:45", "Velocity_kn": 0.0, "Type": "slack"},
            {"Time": f"{DATE} 09:50", "Velocity_kn": -1.8, "Type": "ebb"},
        ]
    }
}


def mock_all_upstreams(respx_mock):
    respx_mock.get(openmeteo.FORECAST_URL).mock(
        return_value=Response(200, json=OPEN_METEO_PAYLOAD)
    )
    respx_mock.get(noaa.STATIONS_URL, params={"type": "tidepredictions"}).mock(
        return_value=Response(200, json=TIDE_STATIONS_PAYLOAD)
    )
    respx_mock.get(noaa.STATIONS_URL, params={"type": "currentpredictions"}).mock(
        return_value=Response(200, json=CURRENT_STATIONS_PAYLOAD)
    )
    respx_mock.get(noaa.DATA_URL, params={"product": "predictions"}).mock(
        return_value=Response(200, json=TIDE_PREDICTIONS_PAYLOAD)
    )
    respx_mock.get(noaa.DATA_URL, params={"product": "currents_predictions"}).mock(
        return_value=Response(200, json=CURRENT_PREDICTIONS_PAYLOAD)
    )


@respx.mock
def test_conditions_aggregates_all_sources(respx_mock, client):
    mock_all_upstreams(respx_mock)

    resp = client.get("/v1/conditions", params={"lat": LAT, "lon": LON, "date": DATE})
    assert resp.status_code == 200
    body = resp.json()

    assert body["weather"]["timezone"] == "America/New_York"
    assert body["weather"]["temp_max_f"] == 88.0
    assert len(body["weather"]["hourly"]) == 24
    assert body["weather"]["hourly"][0]["wind_mph"] == 8.0

    assert body["tides"]["station"]["id"] == "8638610"
    assert body["tides"]["station"]["distance_km"] < 5
    assert len(body["tides"]["events"]) == 4
    assert body["tides"]["events"][0] == {
        "time": f"{DATE} 04:12",
        "type": "H",
        "height_ft": 2.61,
    }

    assert body["currents"]["station"]["id"] == "cb0102"
    types = [e["type"] for e in body["currents"]["events"]]
    assert types == ["flood", "slack", "ebb"]

    # Solunar is computed locally using the Open-Meteo timezone offset;
    # 2026-08-12 is a new moon (total solar eclipse).
    assert body["solunar"]["moon_phase"] == "New Moon"
    assert body["solunar"]["day_rating"] == 5
    assert any(p["kind"] == "major" for p in body["solunar"]["periods"])


@respx.mock
def test_freshwater_spot_omits_tides_but_keeps_weather(respx_mock, client):
    mock_all_upstreams(respx_mock)

    # Middle of North Carolina — hundreds of km from any mocked NOAA station.
    resp = client.get("/v1/conditions", params={"lat": 36.5, "lon": -78.0, "date": DATE})
    assert resp.status_code == 200
    body = resp.json()

    assert body["tides"] is None
    assert body["currents"] is None
    assert body["weather"] is not None
    assert body["solunar"] is not None
    assert any("freshwater" in n or "too far" in n for n in body["notes"])


@respx.mock
def test_weather_outage_still_returns_solunar(respx_mock, client):
    respx_mock.get(openmeteo.FORECAST_URL).mock(return_value=Response(503))
    respx_mock.get(noaa.STATIONS_URL).mock(return_value=Response(503))

    resp = client.get("/v1/conditions", params={"lat": LAT, "lon": LON, "date": DATE})
    assert resp.status_code == 200
    body = resp.json()

    assert body["weather"] is None
    assert body["tides"] is None
    # Solunar never depends on an upstream service.
    assert body["solunar"]["moon_phase"] == "New Moon"
    assert len(body["notes"]) >= 2


@respx.mock
def test_noaa_error_payload_is_handled(respx_mock, client):
    mock_all_upstreams(respx_mock)
    respx_mock.get(noaa.DATA_URL, params={"product": "predictions"}).mock(
        return_value=Response(
            200, json={"error": {"message": "No Predictions data was found."}}
        )
    )

    resp = client.get("/v1/conditions", params={"lat": LAT, "lon": LON, "date": DATE})
    assert resp.status_code == 200
    body = resp.json()
    assert body["tides"] is None
    assert body["currents"] is not None  # currents unaffected
    assert any("Tide data unavailable" in n for n in body["notes"])


def test_conditions_requires_device_id(client):
    del client.headers["X-Device-ID"]
    resp = client.get("/v1/conditions", params={"lat": LAT, "lon": LON})
    assert resp.status_code == 422


def test_conditions_rejects_bad_device_id(client):
    resp = client.get(
        "/v1/conditions",
        params={"lat": LAT, "lon": LON},
        headers={"X-Device-ID": "bad id with spaces!"},
    )
    assert resp.status_code == 401
