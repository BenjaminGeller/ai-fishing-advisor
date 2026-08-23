SAMPLE_CATCH = {
    "species": "Largemouth Bass",
    "length_in": 18.5,
    "weight_lb": 4.2,
    "photo_ref": "local://photos/abc123.jpg",
    "location_name": "Lake Gaston, NC",
    "lat": 36.55,
    "lon": -77.85,
    "caught_at": "2026-08-12T14:30:00Z",
    "bait": "Green pumpkin senko",
    "notes": "Off the dock pilings",
}


def test_create_and_read_catch(client):
    resp = client.post("/v1/catches", json=SAMPLE_CATCH)
    assert resp.status_code == 201
    created = resp.json()
    assert created["species"] == "Largemouth Bass"
    assert created["photo_ref"] == "local://photos/abc123.jpg"
    assert created["conditions"] is None

    resp = client.get(f"/v1/catches/{created['id']}")
    assert resp.status_code == 200
    assert resp.json()["weight_lb"] == 4.2


def test_list_orders_newest_first(client):
    client.post("/v1/catches", json=SAMPLE_CATCH | {"caught_at": "2026-08-10T10:00:00Z"})
    client.post("/v1/catches", json=SAMPLE_CATCH | {"caught_at": "2026-08-12T10:00:00Z"})
    client.post("/v1/catches", json=SAMPLE_CATCH | {"caught_at": "2026-08-11T10:00:00Z"})

    resp = client.get("/v1/catches")
    assert resp.status_code == 200
    dates = [c["caught_at"][:10] for c in resp.json()]
    assert dates == ["2026-08-12", "2026-08-11", "2026-08-10"]


def test_update_catch(client):
    catch_id = client.post("/v1/catches", json=SAMPLE_CATCH).json()["id"]

    resp = client.patch(f"/v1/catches/{catch_id}", json={"weight_lb": 5.1, "notes": "re-weighed"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["weight_lb"] == 5.1
    assert body["notes"] == "re-weighed"
    assert body["species"] == "Largemouth Bass"  # untouched fields preserved


def test_delete_catch(client):
    catch_id = client.post("/v1/catches", json=SAMPLE_CATCH).json()["id"]
    assert client.delete(f"/v1/catches/{catch_id}").status_code == 204
    assert client.get(f"/v1/catches/{catch_id}").status_code == 404


def test_devices_cannot_see_each_others_catches(client):
    catch_id = client.post("/v1/catches", json=SAMPLE_CATCH).json()["id"]

    other = {"X-Device-ID": "other-device-9999"}
    assert client.get("/v1/catches", headers=other).json() == []
    assert client.get(f"/v1/catches/{catch_id}", headers=other).status_code == 404
    assert client.patch(f"/v1/catches/{catch_id}", json={"notes": "x"}, headers=other).status_code == 404
    assert client.delete(f"/v1/catches/{catch_id}", headers=other).status_code == 404
    # Owner still sees it after the failed cross-device delete.
    assert client.get(f"/v1/catches/{catch_id}").status_code == 200


def test_validation_rejects_bad_payloads(client):
    assert client.post("/v1/catches", json={"species": ""}).status_code == 422
    assert client.post("/v1/catches", json=SAMPLE_CATCH | {"lat": 123}).status_code == 422
    assert client.post("/v1/catches", json=SAMPLE_CATCH | {"length_in": -1}).status_code == 422
