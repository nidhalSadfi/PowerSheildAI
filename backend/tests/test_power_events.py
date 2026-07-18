from tests.conftest import run_ticks

from app.services import power_events


def test_no_event_in_normal_operation(db, client):
    run_ticks(db, "NORMAL", 10)
    body = client.get("/api/power/current").json()
    assert body["state"] == "NORMAL"
    assert body["active_event"] is None
    assert body["bus_voltage_v"] > 380


def test_outage_lifecycle(db, client):
    run_ticks(db, "NORMAL", 5)
    run_ticks(db, "UNDERVOLTAGE", 5)
    assert client.get("/api/power/current").json()["state"] in ("VOLTAGE_SAG", "BROWNOUT")

    run_ticks(db, "OUTAGE", 5)
    current = client.get("/api/power/current").json()
    assert current["state"] == "OUTAGE"
    assert current["active_event"]["severity"] == "CRITICAL"
    assert "compressor-b" in current["active_event"]["affected_machine_ids"]

    run_ticks(db, "POWER_RESTORED", 3)
    assert client.get("/api/power/current").json()["state"] == "POWER_RESTORED"

    events = client.get("/api/power/events").json()
    types = [e["event_type"] for e in events]
    assert "OUTAGE" in types
    outage = next(e for e in events if e["event_type"] == "OUTAGE")
    assert outage["ended_at"] is not None
    assert outage["duration_s"] >= 0
    assert outage["min_voltage_v"] <= 10


def test_generator_mode_event(db, client):
    run_ticks(db, "OUTAGE", 3)
    run_ticks(db, "GENERATOR_MODE", 3)
    body = client.get("/api/power/current").json()
    assert body["state"] == "GENERATOR_MODE"
    assert power_events.current_state(db, "factory-1") == "GENERATOR_MODE"
