"""Phase 8 — explainable component & machine health scoring.

Scores start at 100 and subtract named penalties derived from rules, the
anomaly model, trends, recent power events and maintenance state. The full
penalty breakdown is returned so the UI can explain every score.

Degradation is assessed on the last *running* telemetry so an outage does not
mask a damaged bearing (a stopped machine reads ~0 vibration).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import NotFoundError
from app.models import Component, Machine
from app.services import power_events, telemetry_store
from app.services.rules import TrendInputs, evaluate_rules
from app.services.trends import TrendReport, compute_trends
from app.utils import utcnow


def status_for(score: float) -> str:
    if score >= 80:
        return "HEALTHY"
    if score >= 60:
        return "MONITOR"
    if score >= 40:
        return "WARNING"
    return "CRITICAL"


@dataclass
class Penalty:
    code: str
    points: float


@dataclass
class ComponentHealth:
    component_id: str
    name: str
    component_type: str
    score: float = 100.0
    penalties: list[Penalty] = field(default_factory=list)

    @property
    def status(self) -> str:
        return status_for(self.score)

    @property
    def reason_codes(self) -> list[str]:
        return [p.code for p in self.penalties]

    def penalize(self, code: str, points: float) -> None:
        points = round(points, 1)
        if points > 0.5:
            self.penalties.append(Penalty(code, points))
            self.score = max(0.0, round(self.score - points, 1))


@dataclass
class MachineHealth:
    machine_id: str
    score: float
    penalties: list[Penalty]
    limiting_component: str | None
    components: list[ComponentHealth]
    timestamp: object

    @property
    def status(self) -> str:
        return status_for(self.score)

    @property
    def reason_codes(self) -> list[str]:
        codes = [p.code for p in self.penalties]
        for c in self.components:
            codes.extend(c.reason_codes)
        return list(dict.fromkeys(codes))


def _anomaly_for(machine: Machine, reading) -> float:
    from app.ai.inference import get_model

    if machine.machine_type != "compressor" or reading is None:
        return 0.0
    model = get_model()
    if model is None:
        return 0.0
    _, score = model.score_reading(reading)
    return score


def _score_components(machine: Machine, components: list[Component], reading,
                      trend: TrendReport, anomaly: float,
                      active_rule_codes: set[str]) -> list[ComponentHealth]:
    cfg = get_settings()
    th = cfg.rules
    hc = cfg.health
    result = []
    vib = reading.bearing_vibration_mm_s if reading else None
    temp = reading.motor_temperature_c if reading else None
    pres = reading.cooling_pressure_bar if reading else None

    for comp in components:
        ch = ComponentHealth(comp.id, comp.name, comp.component_type)
        if comp.component_type == "BEARING":
            if vib is not None and vib > 2.5:
                ch.penalize("HIGH_VIBRATION",
                            min(60.0, (vib - 2.5) / (th.critical_vibration_mm_s - 2.5) * 45.0))
            if vib is not None and vib > th.critical_vibration_mm_s:
                ch.penalize("CRITICAL_VIBRATION", 20.0)
            if trend.sustained_degradation:
                ch.penalize("SUSTAINED_DEGRADATION", hc.sustained_degradation_penalty)
            ch.penalize("ELEVATED_ANOMALY_SCORE", anomaly * hc.anomaly_component_weight)
        elif comp.component_type == "MOTOR":
            if temp is not None and temp > 58:
                ch.penalize("ELEVATED_TEMPERATURE",
                            min(50.0, (temp - 58) / (th.critical_temperature_c - 58) * 40.0))
            if temp is not None and temp > th.critical_temperature_c:
                ch.penalize("CRITICAL_TEMPERATURE", 20.0)
            if "ELECTRICAL_STRESS" in active_rule_codes:
                ch.penalize("ELECTRICAL_STRESS", 15.0)
            if "UNDERVOLTAGE" in active_rule_codes:
                ch.penalize("UNDERVOLTAGE_STRESS", 10.0)
        elif comp.component_type == "COOLING_CIRCUIT":
            if temp is not None and temp > 62:
                ch.penalize("COOLING_INEFFICIENCY",
                            min(30.0, (temp - 62) / (th.critical_temperature_c - 62) * 25.0))
        elif comp.component_type == "PRESSURE_CIRCUIT":
            if pres is not None and pres < 7.8:
                ch.penalize("LOW_PRESSURE_TREND",
                            min(30.0, (7.8 - pres) / (7.8 - th.low_pressure_bar) * 25.0))
            if pres is not None and pres < th.low_pressure_bar:
                ch.penalize("PRESSURE_LOSS", 40.0)
        result.append(ch)
    return result


def compute_machine_health(db: Session, machine_id: str) -> MachineHealth:
    machine = db.get(Machine, machine_id)
    if machine is None:
        raise NotFoundError(f"Unknown machine '{machine_id}'")

    cfg = get_settings().health
    trend = compute_trends(db, machine_id)
    running = telemetry_store.recent_running_readings(db, machine_id, 5)
    reading = running[-1] if running else None

    active_rule_codes: set[str] = set()
    if reading is not None:
        trend_inputs = TrendInputs(trend.vibration_slope_per_s, trend.temperature_slope_per_s)
        active_rule_codes = {r.rule_code
                             for r in evaluate_rules(reading, get_settings().rules, trend_inputs)}

    anomaly = _anomaly_for(machine, reading)
    components = _score_components(machine, machine.components, reading, trend,
                                   anomaly, active_rule_codes)

    machine_penalties: list[Penalty] = []

    def penalize(code: str, points: float) -> None:
        if points > 0.5:
            machine_penalties.append(Penalty(code, round(points, 1)))

    penalize("ELEVATED_ANOMALY_SCORE", anomaly * cfg.anomaly_machine_weight)
    recent = power_events.recent_event_types(db, machine.factory_id,
                                             cfg.recent_power_event_window_s)
    if "OUTAGE" in recent:
        penalize("RECENT_OUTAGE", cfg.recent_outage_penalty)
    if {"VOLTAGE_SAG", "BROWNOUT"} & recent:
        penalize("RECENT_UNDERVOLTAGE", cfg.recent_undervoltage_penalty)
    if machine.maintenance_state == "INSPECTION_PENDING":
        penalize("MAINTENANCE_PENDING", cfg.maintenance_pending_penalty)
    if machine.maintenance_state == "UNDER_MAINTENANCE":
        penalize("UNDER_MAINTENANCE", 30.0)

    base = min((c.score for c in components), default=100.0)
    score = max(0.0, base - sum(p.points for p in machine_penalties))
    limiting = min(components, key=lambda c: c.score).component_type if components else None

    return MachineHealth(
        machine_id=machine_id,
        score=round(score, 1),
        penalties=machine_penalties,
        limiting_component=limiting,
        components=components,
        timestamp=utcnow(),
    )


def component_health(db: Session, component_id: str) -> ComponentHealth:
    comp = db.get(Component, component_id)
    if comp is None:
        raise NotFoundError(f"Unknown component '{component_id}'")
    mh = compute_machine_health(db, comp.machine_id)
    for ch in mh.components:
        if ch.component_id == component_id:
            return ch
    raise NotFoundError(f"Component '{component_id}' has no health data")
