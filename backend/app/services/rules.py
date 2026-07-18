"""Phase 4 — rule engine. Pure functions; thresholds come from config."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.config import RuleThresholds
from app.models import TelemetryReading
from app.utils import as_utc


@dataclass
class RuleResult:
    rule_code: str
    severity: str  # LOW | MEDIUM | HIGH | CRITICAL
    values: dict[str, float | None]
    timestamp: datetime
    explanation_code: str

    def as_dict(self) -> dict:
        return {
            "rule_code": self.rule_code,
            "severity": self.severity,
            "values": self.values,
            "timestamp": self.timestamp,
            "explanation_code": self.explanation_code,
        }


@dataclass
class TrendInputs:
    """Slopes computed by the trends service, needed by combined rules."""
    vibration_slope_per_s: float | None = None
    temperature_slope_per_s: float | None = None
    extra: dict = field(default_factory=dict)


def evaluate_rules(reading: TelemetryReading, thresholds: RuleThresholds,
                   trend: TrendInputs | None = None) -> list[RuleResult]:
    ts = as_utc(reading.timestamp)
    results: list[RuleResult] = []
    v = reading.voltage_v
    i = reading.current_a
    temp = reading.motor_temperature_c
    vib = reading.bearing_vibration_mm_s
    pres = reading.cooling_pressure_bar

    def add(code: str, severity: str, values: dict, explanation: str) -> None:
        results.append(RuleResult(code, severity, values, ts, explanation))

    if v <= thresholds.outage_voltage_v:
        add("OUTAGE_DETECTED", "CRITICAL", {"voltage_v": v}, "EXPLAIN_OUTAGE")
    elif v < thresholds.undervoltage_v:
        add("UNDERVOLTAGE", "HIGH", {"voltage_v": v}, "EXPLAIN_UNDERVOLTAGE")

    if temp is not None and temp > thresholds.critical_temperature_c:
        add("CRITICAL_TEMPERATURE", "CRITICAL", {"motor_temperature_c": temp},
            "EXPLAIN_CRITICAL_TEMPERATURE")

    if vib is not None and vib > thresholds.critical_vibration_mm_s:
        add("CRITICAL_VIBRATION", "CRITICAL", {"bearing_vibration_mm_s": vib},
            "EXPLAIN_CRITICAL_VIBRATION")

    if pres is not None and pres < thresholds.low_pressure_bar and i > 1:
        add("PRESSURE_LOSS", "HIGH", {"cooling_pressure_bar": pres}, "EXPLAIN_PRESSURE_LOSS")

    if (trend is not None
            and trend.vibration_slope_per_s is not None
            and trend.temperature_slope_per_s is not None
            and trend.vibration_slope_per_s > thresholds.vibration_slope_warn
            and trend.temperature_slope_per_s > thresholds.temperature_slope_warn):
        add("SUSPECTED_BEARING_DEGRADATION", "MEDIUM",
            {"vibration_slope_per_s": trend.vibration_slope_per_s,
             "temperature_slope_per_s": trend.temperature_slope_per_s},
            "EXPLAIN_SUSPECTED_BEARING_DEGRADATION")

    if i > thresholds.high_current_a and thresholds.outage_voltage_v < v < thresholds.stress_voltage_v:
        add("ELECTRICAL_STRESS", "HIGH", {"current_a": i, "voltage_v": v},
            "EXPLAIN_ELECTRICAL_STRESS")

    return results
