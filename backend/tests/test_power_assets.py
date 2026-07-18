from tests.conftest import run_ticks


def test_power_assets_seeded(client):
    assets = client.get("/api/power-assets").json()
    by_id = {a["id"]: a for a in assets}
    assert set(by_id) == {"grid-main", "generator-main", "ups-main"}
    ups = by_id["ups-main"]
    assert ups["asset_type"] == "UPS"
    assert ups["fuel_level_percent"] == 100.0
    grid = by_id["grid-main"]
    assert grid["asset_type"] == "GRID"
    assert grid["available"] is True
    gen = by_id["generator-main"]
    assert gen["asset_type"] == "GENERATOR"
    assert gen["status"] == "STANDBY"
    assert gen["rated_power_kw"] == 180.0
    assert gen["fuel_level_percent"] == 85.0
    assert gen["remaining_capacity_kw"] == 180.0


def test_grid_availability_follows_scenario(db, client):
    run_ticks(db, "NORMAL", 3)
    source = client.get("/api/power/source").json()
    assert source["grid_available"] is True
    assert source["active_source"] == "GRID"
    assert source["bus_voltage_v"] > 380
    assert abs(source["bus_frequency_hz"] - 50) < 1

    run_ticks(db, "OUTAGE", 2)
    source = client.get("/api/power/source").json()
    assert source["grid_available"] is False
    assert source["active_source"] in ("NONE", "TRANSFER_TO_GENERATOR")


def test_generator_telemetry_persisted(db, client):
    run_ticks(db, "OUTAGE", 25)  # generator starts and runs
    history = client.get("/api/power-assets/generator-main/telemetry/history").json()
    assert len(history) >= 20
    latest = client.get("/api/power-assets/generator-main/telemetry/latest").json()
    assert latest["fuel_level_percent"] is not None
    assert latest["runtime_hours"] > 0
    assert latest["voltage_v"] > 380  # running by now


def test_generator_health_endpoint(db, client):
    run_ticks(db, "NORMAL", 2)
    health = client.get("/api/power-assets/generator-main/health").json()
    assert health["score"] >= 80
    assert health["status"] == "HEALTHY"

    grid_health = client.get("/api/power-assets/grid-main/health").json()
    assert grid_health["score"] == 100.0


def test_unknown_asset_is_structured_404(client):
    res = client.get("/api/power-assets/ghost")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "NOT_FOUND"
