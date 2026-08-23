from types import SimpleNamespace

import pytest

from app.schemas import AdviceOutput, LikelySpecies, Recommendation, TimeWindow
from app.services import advisor as advisor_service

SAMPLE_ADVICE = AdviceOutput(
    likely_species=[
        LikelySpecies(name="Striped Bass", confidence="high", why="Moving tide plus low light."),
        LikelySpecies(name="Speckled Trout", confidence="medium", why="Warm shallows at dusk."),
    ],
    recommendations=[
        Recommendation(
            kind="lure",
            name="White bucktail jig",
            details="3/4 oz, slow-rolled near pilings",
            why="Mimics baitfish pushed by the flood current.",
        ),
        Recommendation(
            kind="bait",
            name="Cut menhaden",
            details="Fish-finder rig on the bottom",
            why="Scent trail works in stained water.",
        ),
    ],
    best_windows=[
        TimeWindow(start="05:30", end="07:30", reason="Sunrise plus flood tide."),
    ],
    where_to_cast="Cast up-current of the bridge pilings, 8-15 ft of water.",
    day_rating=8,
    rationale="New moon plus a strong afternoon flood makes this a feed day.",
)

SAMPLE_CONDITIONS = {
    "lat": 36.95,
    "lon": -76.33,
    "date": "2026-08-12",
    "solunar": {
        "moon_phase": "New Moon",
        "moon_illumination": 0.0,
        "day_rating": 5,
        "periods": [
            {"start": "12:14", "end": "14:14", "kind": "major", "trigger": "moon overhead"}
        ],
    },
    "notes": [],
}


class FakeMessages:
    def __init__(self, output=SAMPLE_ADVICE, stop_reason="end_turn"):
        self.output = output
        self.stop_reason = stop_reason
        self.calls = []

    async def parse(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(parsed_output=self.output, stop_reason=self.stop_reason)


@pytest.fixture()
def fake_messages(monkeypatch):
    fake = FakeMessages()
    monkeypatch.setattr(
        advisor_service,
        "get_anthropic_client",
        lambda settings: SimpleNamespace(messages=fake),
    )
    return fake


def advice_request(**overrides):
    body = {
        "lat": 36.95,
        "lon": -76.33,
        "location_name": "Chesapeake Bay Bridge Tunnel",
        "date": "2026-08-12",
        "conditions": SAMPLE_CONDITIONS,
    }
    body.update(overrides)
    return body


def test_advice_returns_structured_output(client, fake_messages):
    resp = client.post("/v1/advice", json=advice_request())
    assert resp.status_code == 200
    body = resp.json()

    assert body["advice"]["likely_species"][0]["name"] == "Striped Bass"
    assert body["advice"]["day_rating"] == 8
    assert body["advice"]["best_windows"][0]["start"] == "05:30"
    assert {r["kind"] for r in body["advice"]["recommendations"]} == {"lure", "bait"}
    assert body["conditions"]["solunar"]["moon_phase"] == "New Moon"
    assert body["model"] == "claude-test"


def test_prompt_includes_conditions_and_location(client, fake_messages):
    client.post("/v1/advice", json=advice_request(target_species="Striped Bass"))

    assert len(fake_messages.calls) == 1
    call = fake_messages.calls[0]
    prompt = call["messages"][0]["content"]

    assert "Chesapeake Bay Bridge Tunnel" in prompt
    assert "New Moon" in prompt
    assert "moon overhead" in prompt
    assert "Striped Bass" in prompt
    assert call["model"] == "claude-test"
    assert call["output_format"] is AdviceOutput
    assert "expert fishing guide" in call["system"]


def test_kid_mode_changes_prompt_style(client, fake_messages):
    client.post("/v1/advice", json=advice_request(kid_mode=True))
    kid_prompt = fake_messages.calls[0]["messages"][0]["content"]
    assert "child aged 6-10" in kid_prompt

    client.post("/v1/advice", json=advice_request(kid_mode=False))
    adult_prompt = fake_messages.calls[1]["messages"][0]["content"]
    assert "child aged 6-10" not in adult_prompt


def test_rate_limit_per_device(client, fake_messages):
    # Test settings allow 3 advice calls per device per day.
    for _ in range(3):
        assert client.post("/v1/advice", json=advice_request()).status_code == 200

    resp = client.post("/v1/advice", json=advice_request())
    assert resp.status_code == 429
    assert "Retry-After" in resp.headers
    assert "limit" in resp.json()["detail"].lower()

    # A different device still has quota.
    resp = client.post(
        "/v1/advice", json=advice_request(), headers={"X-Device-ID": "other-device-9999"}
    )
    assert resp.status_code == 200


def test_rate_limit_consumed_before_model_call(client, fake_messages):
    for _ in range(4):
        client.post("/v1/advice", json=advice_request())
    # The 4th request was rejected before reaching the model.
    assert len(fake_messages.calls) == 3


def test_model_refusal_maps_to_503(client, monkeypatch):
    fake = FakeMessages(output=None, stop_reason="refusal")
    monkeypatch.setattr(
        advisor_service,
        "get_anthropic_client",
        lambda settings: SimpleNamespace(messages=fake),
    )
    resp = client.post("/v1/advice", json=advice_request())
    assert resp.status_code == 503


def test_missing_api_key_maps_to_503(client, test_settings):
    test_settings.anthropic_api_key = ""
    resp = client.post("/v1/advice", json=advice_request())
    assert resp.status_code == 503
    assert "ANTHROPIC_API_KEY" in resp.json()["detail"]


def test_advice_requires_device_id(client):
    del client.headers["X-Device-ID"]
    resp = client.post("/v1/advice", json=advice_request())
    assert resp.status_code == 422
