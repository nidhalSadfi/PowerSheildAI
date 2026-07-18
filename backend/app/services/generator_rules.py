"""Deterministic generator rules — thresholds from configuration, results in
the same RuleResult shape as the machine rule engine."""
from __future__ import annotations

from datetime import datetime

from app.config import get_settings
from app.models import PowerAsset
from app.services.rules import RuleResult
from app.utils import utcnow


def evaluate_generator_rules(gen: PowerAsset, at: datetime | None = None) -> list[RuleResult]:
    cfg = get_settings().generator
    ts = at or utcnow()
    results: list[RuleResult] = []
    running = gen.status in ("RUNNING", "OVERLOADED")

    def add(code: str, severity: str, values: dict, explanation: str) -> None:
        results.append(RuleResult(code, severity, values, ts, explanation))

    fuel = gen.fuel_level_percent
    if fuel is not None:
        if fuel < cfg.fuel_critical_pct:
            add("GEN_FUEL_CRITICAL", "CRITICAL", {"fuel_level_percent": fuel},
                "EXPLAIN_GEN_FUEL_CRITICAL")
        elif fuel < cfg.fuel_warning_pct:
            add("GEN_FUEL_LOW", "MEDIUM", {"fuel_level_percent": fuel},
                "EXPLAIN_GEN_FUEL_LOW")

    if running and gen.oil_pressure_bar is not None \
            and gen.oil_pressure_bar < cfg.oil_pressure_min_bar:
        add("GEN_OIL_PRESSURE_LOW", "CRITICAL",
            {"oil_pressure_bar": gen.oil_pressure_bar}, "EXPLAIN_GEN_OIL_PRESSURE_LOW")

    if gen.coolant_temperature_c is not None \
            and gen.coolant_temperature_c > cfg.coolant_max_c:
        add("GEN_COOLANT_TEMPERATURE_HIGH", "CRITICAL",
            {"coolant_temperature_c": gen.coolant_temperature_c},
            "EXPLAIN_GEN_COOLANT_TEMPERATURE_HIGH")

    if gen.battery_voltage_v is not None and gen.battery_voltage_v < cfg.battery_min_v:
        add("GEN_BATTERY_VOLTAGE_LOW", "MEDIUM",
            {"battery_voltage_v": gen.battery_voltage_v}, "EXPLAIN_GEN_BATTERY_VOLTAGE_LOW")

    if running and gen.voltage_v is not None \
            and abs(gen.voltage_v - cfg.nominal_voltage_v) > cfg.voltage_tolerance_v:
        add("GEN_OUTPUT_VOLTAGE_UNSTABLE", "HIGH",
            {"voltage_v": gen.voltage_v, "nominal_v": cfg.nominal_voltage_v},
            "EXPLAIN_GEN_OUTPUT_VOLTAGE_UNSTABLE")

    if running and gen.frequency_hz is not None \
            and abs(gen.frequency_hz - cfg.nominal_frequency_hz) > cfg.frequency_tolerance_hz:
        add("GEN_FREQUENCY_UNSTABLE", "HIGH",
            {"frequency_hz": gen.frequency_hz, "nominal_hz": cfg.nominal_frequency_hz},
            "EXPLAIN_GEN_FREQUENCY_UNSTABLE")

    if gen.current_load_kw is not None and gen.rated_power_kw \
            and gen.current_load_kw > gen.rated_power_kw:
        add("GEN_OVERLOAD", "CRITICAL",
            {"current_load_kw": gen.current_load_kw, "rated_power_kw": gen.rated_power_kw},
            "EXPLAIN_GEN_OVERLOAD")

    if gen.status == "FAULT" and gen.last_failure_code == "STARTUP_FAILURE":
        add("GEN_STARTUP_FAILURE", "CRITICAL", {"state_elapsed_s": gen.state_elapsed_s},
            "EXPLAIN_GEN_STARTUP_FAILURE")

    return results


_PENALTIES = {
    "GEN_FUEL_LOW": 10.0,
    "GEN_FUEL_CRITICAL": 25.0,
    "GEN_OIL_PRESSURE_LOW": 25.0,
    "GEN_COOLANT_TEMPERATURE_HIGH": 25.0,
    "GEN_BATTERY_VOLTAGE_LOW": 10.0,
    "GEN_OUTPUT_VOLTAGE_UNSTABLE": 15.0,
    "GEN_FREQUENCY_UNSTABLE": 15.0,
    "GEN_OVERLOAD": 25.0,
    "GEN_STARTUP_FAILURE": 30.0,
}


def generator_health(gen: PowerAsset, rules: list[RuleResult] | None = None
                     ) -> tuple[float, list[tuple[str, float]]]:
    """Explainable 0-100 health score derived from active rules and state."""
    rules = rules if rules is not None else evaluate_generator_rules(gen)
    penalties: list[tuple[str, float]] = [
        (r.rule_code, _PENALTIES.get(r.rule_code, 10.0)) for r in rules]
    if gen.status == "FAULT" and gen.last_failure_code not in (None, "STARTUP_FAILURE"):
        penalties.append(("GENERATOR_FAULT", 40.0))
    if gen.status == "UNAVAILABLE":
        penalties.append(("GENERATOR_UNAVAILABLE", 50.0))
    if gen.maintenance_state != "NONE":
        penalties.append(("GENERATOR_IN_MAINTENANCE", 15.0))
    score = max(0.0, 100.0 - sum(p for _, p in penalties))
    return round(score, 1), penalties
