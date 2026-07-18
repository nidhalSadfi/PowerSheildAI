def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["model_available"] is True


def test_factories(client):
    factories = client.get("/api/factories").json()
    assert len(factories) == 1
    f = client.get("/api/factories/factory-1").json()
    assert f["name"] == "Smart Cold Chain Factory"
    assert f["generator_capacity_kw"] == 180.0
    assert f["nominal_voltage_v"] == 400.0
    assert f["currency"] == "TND"


def test_factory_not_found_is_structured(client):
    res = client.get("/api/factories/nope")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "NOT_FOUND"


def test_machines_and_components(client):
    machines = client.get("/api/machines").json()
    assert len(machines) == 6
    by_id = {m["id"]: m for m in machines}
    assert by_id["compressor-b"]["priority"] == 9
    assert by_id["cold-storage-b"]["depends_on_id"] == "compressor-b"
    assert by_id["cold-storage-b"]["fallback_depends_on_id"] == "compressor-a"
    total_kw = sum(m["rated_power_kw"] for m in machines)
    assert total_kw == 305.0

    comps = client.get("/api/machines/compressor-b/components").json()
    assert {c["component_type"] for c in comps} == {
        "MOTOR", "BEARING", "COOLING_CIRCUIT", "PRESSURE_CIRCUIT"}
