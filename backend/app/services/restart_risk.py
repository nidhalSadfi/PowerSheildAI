"""Phase 10 — restart-risk assessment.

Risk score 0..100 (higher = riskier) built from named contributions; the
decision code maps from thresholds, with BLOCKED reserved for hard blockers
(active critical readings, near-zero health, machine under maintenance).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import NotFoundError
from app.models import Machine
from app.services import power_events, telemetry_store
from app.services.health import MachineHealth, compute_machine_health
from app.services.trends import compute_trends
from app.utils import utcnow

DECISION_ACTIONS = {
    "SAFE_TO_RESTART": "START_NORMALLY",
    "RESTART_WITH_MONITORING": "START_WITH_CLOSE_MONITORING",
    "INSPECTION_REQUIRED": "SCHEDULE_BEARING_INSPECTION",
    "BLOCKED": "DO_NOT_START",
}


@dataclass
class RestartRisk:
    machine_id: str
    risk_score: float
    decision_code: str
    reason_codes: list[str]
    required_action_code: str
    inputs: dict[str, Any]
    timestamp: object


def _bearing_health(mh: MachineHealth) -> float:
    for c in mh.components:
        if c.component_type == "BEARING":
            return c.score
    return mh.score


def assess_restart_risk(db: Session, machine_id: str,
                        health: MachineHealth | None = None) -> RestartRisk:
    machine = db.get(Machine, machine_id)
    if machine is None:
        raise NotFoundError(f"Unknown machine '{machine_id}'")

    cfg = get_settings().restart_risk
    th = get_settings().rules
    mh = health or compute_machine_health(db, machine_id)
    trend = compute_trends(db, machine_id)
    bearing = _bearing_health(mh)

    from app.ai.inference import get_model
    model = get_model()
    running = telemetry_store.recent_running_readings(db, machine_id, 5)
    last_running = running[-1] if running else None
    anomaly = 0.0
    if model is not None and machine.machine_type == "compressor" and last_running is not None:
        _, anomaly = model.score_reading(last_running)

    latest = telemetry_store.latest_reading(db, machine_id)
    current_temp = latest.motor_temperature_c if latest else None

    recent = power_events.recent_event_types(
        db, machine.factory_id, get_settings().health.recent_power_event_window_s)

    risk = 0.0
    reasons: list[str] = []

    def add(points: float, code: str) -> None:
        nonlocal risk
        if points > 0.5:
            risk += points
            reasons.append(code)

    add((100 - mh.score) * cfg.machine_health_weight, "REDUCED_MACHINE_HEALTH")
    add((100 - bearing) * cfg.bearing_health_weight, "CRITICAL_BEARING_HEALTH"
        if bearing < 40 else "REDUCED_BEARING_HEALTH")
    add(anomaly * cfg.anomaly_weight, "ELEVATED_ANOMALY_SCORE")
    if trend.sustained_degradation:
        add(cfg.sustained_degradation_points, "SUSTAINED_DEGRADATION")
    if "OUTAGE" in recent:
        add(cfg.recent_outage_points, "RECENT_OUTAGE")
    if {"VOLTAGE_SAG", "BROWNOUT"} & recent:
        add(cfg.recent_undervoltage_points, "RECENT_UNDERVOLTAGE")
    if current_temp is not None and current_temp > th.critical_temperature_c:
        add(cfg.critical_temperature_points, "CRITICAL_CURRENT_TEMPERATURE")
    elif current_temp is not None and current_temp > 75:
        add(cfg.elevated_temperature_points, "ELEVATED_CURRENT_TEMPERATURE")
    if machine.maintenance_state == "INSPECTION_PENDING":
        add(cfg.maintenance_pending_points, "MAINTENANCE_PENDING")

    risk = min(100.0, risk)

    hard_block = (
        machine.maintenance_state == "UNDER_MAINTENANCE"
        or mh.score < cfg.hard_block_health_below
        or (current_temp is not None and current_temp > th.critical_temperature_c)
        or (latest is not None and latest.bearing_vibration_mm_s is not None
            and latest.bearing_vibration_mm_s > th.critical_vibration_mm_s)
    )

    if machine.maintenance_state == "UNDER_MAINTENANCE":
        decision = "BLOCKED"
        reasons.append("UNDER_MAINTENANCE")
    elif hard_block:
        decision = "BLOCKED" if risk >= cfg.inspection_below else "INSPECTION_REQUIRED"
        reasons.append("ACTIVE_CRITICAL_CONDITION")
    elif risk < cfg.safe_below:
        decision = "SAFE_TO_RESTART"
    elif risk < cfg.monitoring_below:
        decision = "RESTART_WITH_MONITORING"
    else:
        # Without an active hard blocker the strongest call is inspection.
        decision = "INSPECTION_REQUIRED"

    inputs = {
        "machine_health": mh.score,
        "machine_health_status": mh.status,
        "bearing_health": round(bearing, 1),
        "anomaly_score": round(anomaly, 3),
        "sustained_degradation": trend.sustained_degradation,
        "consecutive_anomalies": trend.consecutive_anomaly_count,
        "recent_power_events": sorted(recent),
        "current_temperature_c": current_temp,
        "maintenance_state": machine.maintenance_state,
    }

    return RestartRisk(
        machine_id=machine_id,
        risk_score=round(risk, 1),
        decision_code=decision,
        reason_codes=list(dict.fromkeys(reasons)),
        required_action_code=DECISION_ACTIONS[decision],
        inputs=inputs,
        timestamp=utcnow(),
    )
