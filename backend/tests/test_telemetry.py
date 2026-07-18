VALID = {
    "machine_id": "compressor-b",
    "source": "WOKWI",
    "voltage_v": 400.2,
    "current_a": 41.0,
    "motor_temperature_c": 54.3,
    "bearing_vibration_mm_s": 2.1,
    "cooling_pressure_bar": 8.0,
}


def test_ingest_valid(client):
    res = client.post("/api/telemetry", json=VALID)
    assert res.status_code == 201
    body = res.json()
    assert body["source"] == "WOKWI"
    latest = client.get("/api/machines/compressor-b/telemetry/latest").json()
    assert latest["id"] == body["id"]


def test_ingest_unknown_machine(client):
    res = client.post("/api/telemetry", json={**VALID, "machine_id": "ghost"})
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "NOT_FOUND"


def test_ingest_invalid_values(client):
    res = client.post("/api/telemetry", json={**VALID, "voltage_v": -5})
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"

    res = client.post("/api/telemetry", json={**VALID, "source": "SATELLITE"})
    assert res.status_code == 422


def test_all_sources_share_pipeline(client):
    for source in ("MOCK", "WOKWI", "REAL"):
        res = client.post("/api/telemetry", json={**VALID, "source": source})
        assert res.status_code == 201
    history = client.get("/api/machines/compressor-b/telemetry/history").json()
    assert {h["source"] for h in history} == {"MOCK", "WOKWI", "REAL"}


def test_history_limit(client):
    for _ in range(5):
        client.post("/api/telemetry", json=VALID)
    history = client.get("/api/machines/compressor-b/telemetry/history?limit=3").json()
    assert len(history) == 3
