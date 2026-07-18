"""Backup-generator state machine and simulated telemetry.

States: OFF, STANDBY, STARTING, STABILIZING, RUNNING, OVERLOADED, FAULT,
MAINTENANCE, UNAVAILABLE.

Time advances in simulated seconds via the simulator tick — no wall-clock
sleeps. PowerShield only *simulates* the generator for decision support; it
never claims to control real switchgear.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import numpy as np
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import PowerAsset, PowerAssetTelemetry
from app.seed import GENERATOR_ASSET_ID

RUNNING_STATES = {"RUNNING", "OVERLOADED"}
STARTABLE_STATES = {"OFF", "STANDBY"}


@dataclass
class GeneratorConditions:
    """Scenario-driven fault injections applied during advance()."""
    start_failure: bool = False
    forced_load_kw: float | None = None
    unstable_output: bool = False
    overheating: bool = False
    unavailable: bool = False
    fuel_drain_multiplier: float = 1.0


def get_generator(db: Session) -> PowerAsset | None:
    return db.get(PowerAsset, GENERATOR_ASSET_ID)


def is_supplying(gen: PowerAsset | None) -> bool:
    return gen is not None and gen.status in RUNNING_STATES and not gen.stopping


def can_start(gen: PowerAsset) -> tuple[bool, str | None]:
    cfg = get_settings().generator
    if not gen.available or gen.status == "UNAVAILABLE":
        return False, "GENERATOR_UNAVAILABLE"
    if gen.maintenance_state != "NONE" or gen.status == "MAINTENANCE":
        return False, "GENERATOR_IN_MAINTENANCE"
    if gen.status == "FAULT":
        return False, "GENERATOR_FAULT"
    if (gen.fuel_level_percent or 0.0) < cfg.min_fuel_to_start_pct:
        return False, "FUEL_TOO_LOW_TO_START"
    return True, None


def request_start(gen: PowerAsset, at: datetime) -> bool:
    """Simulated start request (decision support — nothing physical happens)."""
    if gen.status not in STARTABLE_STATES:
        return False
    ok, reason = can_start(gen)
    if not ok:
        gen.last_failure_code = reason
        return False
    _transition(gen, "STARTING")
    gen.stopping = False
    gen.last_failure_code = None
    gen.last_started_at = at.replace(tzinfo=None)
    return True


def request_stop(gen: PowerAsset) -> None:
    """Begin cooldown: unloaded run, then STANDBY."""
    if gen.status in RUNNING_STATES:
        gen.stopping = True
        gen.state_elapsed_s = 0.0
        gen.current_load_kw = 0.0


def _transition(gen: PowerAsset, state: str) -> None:
    gen.status = state
    gen.state_elapsed_s = 0.0


def expected_state_duration(gen: PowerAsset) -> float | None:
    cfg = get_settings().generator
    if gen.status == "STARTING":
        return cfg.start_delay_s
    if gen.status == "STABILIZING":
        return cfg.stabilize_delay_s
    if gen.stopping and gen.status in RUNNING_STATES:
        return cfg.cooldown_s
    return None


def output_stable(gen: PowerAsset) -> bool:
    cfg = get_settings().generator
    if gen.voltage_v is None or gen.frequency_hz is None:
        return False
    return (abs(gen.voltage_v - cfg.nominal_voltage_v) <= cfg.voltage_tolerance_v
            and abs(gen.frequency_hz - cfg.nominal_frequency_hz) <= cfg.frequency_tolerance_hz)


def advance(db: Session, gen: PowerAsset, dt_s: float, load_kw: float,
            conditions: GeneratorConditions, rng: np.random.Generator,
            at: datetime) -> None:
    """One simulated time step: state transitions + telemetry fields."""
    cfg = get_settings().generator
    gen.state_elapsed_s += dt_s

    if conditions.unavailable:
        gen.status = "UNAVAILABLE"
        gen.available = False
        gen.current_load_kw = 0.0
    elif gen.status == "UNAVAILABLE" and not conditions.unavailable:
        gen.available = True
        _transition(gen, "STANDBY")

    if gen.maintenance_state != "NONE" and gen.status in STARTABLE_STATES:
        gen.status = "MAINTENANCE"

    if conditions.forced_load_kw is not None and gen.status in RUNNING_STATES:
        load_kw = conditions.forced_load_kw

    if gen.status == "STARTING":
        if gen.state_elapsed_s >= cfg.start_delay_s:
            if conditions.start_failure or (gen.battery_voltage_v or 99) < cfg.battery_min_v:
                _transition(gen, "FAULT")
                gen.last_failure_code = "STARTUP_FAILURE"
            else:
                _transition(gen, "STABILIZING")
    elif gen.status == "STABILIZING":
        if gen.state_elapsed_s >= cfg.stabilize_delay_s and output_stable(gen):
            _transition(gen, "RUNNING")
    elif gen.status in RUNNING_STATES:
        if gen.stopping:
            if gen.state_elapsed_s >= cfg.cooldown_s:
                gen.stopping = False
                _transition(gen, "STANDBY")
            load_kw = 0.0
        rated = gen.rated_power_kw or 0.0
        if not gen.stopping:
            if load_kw > rated and gen.status != "OVERLOADED":
                _transition(gen, "OVERLOADED")
            elif load_kw <= rated and gen.status == "OVERLOADED":
                _transition(gen, "RUNNING")
        gen.current_load_kw = round(load_kw, 1)

        # fuel burn proportional to load
        rated = max(rated, 1.0)
        burn = (cfg.fuel_pct_per_min_full_load / 60.0) * dt_s \
            * max(0.2, load_kw / rated) * conditions.fuel_drain_multiplier
        gen.fuel_level_percent = max(0.0, (gen.fuel_level_percent or 0.0) - burn)
        gen.runtime_hours = (gen.runtime_hours or 0.0) + dt_s / 3600.0
        if gen.fuel_level_percent <= 0.0:
            _transition(gen, "FAULT")
            gen.last_failure_code = "FUEL_EXHAUSTED"
        if conditions.overheating and (gen.coolant_temperature_c or 0) > cfg.coolant_max_c + 10:
            _transition(gen, "FAULT")
            gen.last_failure_code = "COOLANT_OVERTEMPERATURE"

    _update_operating_values(gen, dt_s, conditions, rng)
    _persist_telemetry(db, gen, at)


def _update_operating_values(gen: PowerAsset, dt_s: float,
                             conditions: GeneratorConditions,
                             rng: np.random.Generator) -> None:
    cfg = get_settings().generator
    n = rng.normal
    running = gen.status in RUNNING_STATES
    energized = running or gen.status == "STABILIZING"

    if energized:
        if conditions.unstable_output and running:
            gen.voltage_v = round(float(n(cfg.nominal_voltage_v, 22)), 1)
            gen.frequency_hz = round(float(n(cfg.nominal_frequency_hz, 2.2)), 2)
        elif gen.status == "STABILIZING":
            # converging toward nominal during stabilization
            progress = min(1.0, gen.state_elapsed_s / max(cfg.stabilize_delay_s, 1e-6))
            spread_v = 30 * (1 - progress) + 4
            gen.voltage_v = round(float(n(cfg.nominal_voltage_v, spread_v / 3)), 1)
            gen.frequency_hz = round(float(n(cfg.nominal_frequency_hz, 0.6 * (1 - progress) + 0.08)), 2)
        else:
            gen.voltage_v = round(float(n(cfg.nominal_voltage_v, 2.5)), 1)
            gen.frequency_hz = round(float(n(cfg.nominal_frequency_hz, 0.08)), 2)
        gen.oil_pressure_bar = round(float(np.clip(n(cfg.oil_pressure_nominal_bar, 0.15), 0, 8)), 2)
        target_coolant = 105.0 if conditions.overheating else cfg.coolant_nominal_c
        current = gen.coolant_temperature_c or 24.0
        gen.coolant_temperature_c = round(current + (target_coolant - current) * min(1.0, 0.02 * dt_s), 1)
    else:
        gen.voltage_v = 0.0
        gen.frequency_hz = 0.0
        gen.oil_pressure_bar = round(max(0.0, (gen.oil_pressure_bar or 0.0) - 0.3 * dt_s), 2)
        current = gen.coolant_temperature_c or 24.0
        gen.coolant_temperature_c = round(max(24.0, current - 0.15 * dt_s), 1)
        if not running:
            gen.current_load_kw = 0.0

    gen.battery_voltage_v = round(float(np.clip(
        n(cfg.battery_nominal_v if gen.status != "STARTING" else cfg.battery_nominal_v - 2.2, 0.1),
        18, 29)), 2)


def _persist_telemetry(db: Session, gen: PowerAsset, at: datetime) -> None:
    db.add(PowerAssetTelemetry(
        asset_id=gen.id,
        timestamp=at.replace(tzinfo=None),
        voltage_v=gen.voltage_v,
        frequency_hz=gen.frequency_hz,
        current_load_kw=gen.current_load_kw,
        fuel_level_percent=round(gen.fuel_level_percent or 0.0, 2),
        coolant_temperature_c=gen.coolant_temperature_c,
        oil_pressure_bar=gen.oil_pressure_bar,
        battery_voltage_v=gen.battery_voltage_v,
        runtime_hours=round(gen.runtime_hours or 0.0, 3),
    ))
    _trim_history(db, gen.id)


def _trim_history(db: Session, asset_id: str) -> None:
    cap = get_settings().simulator.history_cap_per_machine
    count = db.execute(select(func.count()).select_from(PowerAssetTelemetry)
                       .where(PowerAssetTelemetry.asset_id == asset_id)).scalar_one()
    if count > cap + 200:
        cutoff = db.execute(select(PowerAssetTelemetry.id)
                            .where(PowerAssetTelemetry.asset_id == asset_id)
                            .order_by(PowerAssetTelemetry.id.desc())
                            .offset(cap).limit(1)).scalar_one()
        db.execute(delete(PowerAssetTelemetry)
                   .where(PowerAssetTelemetry.asset_id == asset_id,
                          PowerAssetTelemetry.id <= cutoff))
