from tests.conftest import run_ticks

from app.services.health import compute_machine_health
from app.services.trends import compute_trends


def test_normal_operation_no_sustained_degradation(db):
    run_ticks(db, "NORMAL", 40)
    report = compute_trends(db, "compressor-b")
    assert report.sample_count > 0
    assert report.sustained_degradation is False
    assert report.moving_averages["bearing_vibration_mm_s"] < 2.6


def test_single_noisy_reading_is_not_degradation(db, client):
    run_ticks(db, "NORMAL", 30)
    # one absurd spike injected through the normal pipeline
    client.post("/api/telemetry", json={
        "machine_id": "compressor-b", "voltage_v": 400, "current_a": 41,
        "motor_temperature_c": 80, "bearing_vibration_mm_s": 6.5,
        "cooling_pressure_bar": 8.0})
    report = compute_trends(db, "compressor-b")
    assert report.sustained_degradation is False


def test_degradation_produces_slopes_and_sustained_flag(db):
    run_ticks(db, "NORMAL", 20)
    run_ticks(db, "EARLY_BEARING_DEGRADATION", 60)
    report = compute_trends(db, "compressor-b")
    assert report.consecutive_anomaly_count >= 5
    assert report.sustained_degradation is True
    assert report.moving_averages["bearing_vibration_mm_s"] > 3.2


def test_health_normal_is_healthy(db):
    run_ticks(db, "NORMAL", 30)
    mh = compute_machine_health(db, "compressor-b")
    assert mh.status == "HEALTHY"
    assert mh.score >= 80


def test_health_degrades_with_bearing_wear(db):
    run_ticks(db, "NORMAL", 20)
    run_ticks(db, "EARLY_BEARING_DEGRADATION", 80)
    mh = compute_machine_health(db, "compressor-b")
    assert mh.score < 80
    assert mh.limiting_component == "BEARING"
    codes = mh.reason_codes
    assert "HIGH_VIBRATION" in codes
    assert "SUSTAINED_DEGRADATION" in codes
    bearing = next(c for c in mh.components if c.component_type == "BEARING")
    assert bearing.score < 60
    # penalty breakdown must explain the score
    import pytest
    assert bearing.score == pytest.approx(
        100 - sum(p.points for p in bearing.penalties), abs=0.05)

    # healthy sibling unaffected
    a = compute_machine_health(db, "compressor-a")
    assert a.status == "HEALTHY"


def test_health_endpoint_shapes(db, client):
    run_ticks(db, "NORMAL", 15)
    body = client.get("/api/machines/compressor-b/health").json()
    assert {"score", "status", "penalties", "limiting_component",
            "reason_codes", "components", "timestamp"} <= set(body)
    comp = client.get("/api/components/compressor-b-bearing/health").json()
    assert comp["component_type"] == "BEARING"
    assert comp["status"] in ("HEALTHY", "MONITOR", "WARNING", "CRITICAL")
