from tests.conftest import run_ticks

from app.models import Machine
from app.services.restart_risk import assess_restart_risk


def test_healthy_machine_is_safe(db):
    run_ticks(db, "NORMAL", 30)
    risk = assess_restart_risk(db, "compressor-a")
    assert risk.decision_code == "SAFE_TO_RESTART"
    assert risk.risk_score < 20
    assert risk.required_action_code == "START_NORMALLY"


def test_degraded_compressor_b_requires_inspection_after_outage(db):
    run_ticks(db, "NORMAL", 20)
    run_ticks(db, "EARLY_BEARING_DEGRADATION", 80)
    run_ticks(db, "UNDERVOLTAGE", 20)
    run_ticks(db, "OUTAGE", 5)
    run_ticks(db, "GENERATOR_MODE", 5)

    risk = assess_restart_risk(db, "compressor-b")
    assert risk.decision_code == "INSPECTION_REQUIRED"
    assert "SUSTAINED_DEGRADATION" in risk.reason_codes
    assert "RECENT_UNDERVOLTAGE" in risk.reason_codes
    assert risk.inputs["bearing_health"] < 60
    assert risk.inputs["sustained_degradation"] is True
    assert risk.required_action_code == "SCHEDULE_BEARING_INSPECTION"


def test_active_critical_vibration_blocks_or_requires_inspection(db):
    run_ticks(db, "NORMAL", 20)
    run_ticks(db, "ADVANCED_BEARING_DEGRADATION", 120)
    risk = assess_restart_risk(db, "compressor-b")
    assert risk.decision_code in ("BLOCKED", "INSPECTION_REQUIRED")
    assert "ACTIVE_CRITICAL_CONDITION" in risk.reason_codes


def test_under_maintenance_is_blocked(db):
    run_ticks(db, "NORMAL", 10)
    db.get(Machine, "packaging-line").maintenance_state = "UNDER_MAINTENANCE"
    db.commit()
    risk = assess_restart_risk(db, "packaging-line")
    assert risk.decision_code == "BLOCKED"
    assert risk.required_action_code == "DO_NOT_START"


def test_endpoint_returns_snapshot(db, client):
    run_ticks(db, "NORMAL", 10)
    body = client.get("/api/machines/compressor-b/restart-risk").json()
    assert {"risk_score", "decision_code", "reason_codes",
            "required_action_code", "inputs", "timestamp"} <= set(body)
    assert body["inputs"]["maintenance_state"] == "NONE"
