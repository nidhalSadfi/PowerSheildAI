"""Phase 3 — single telemetry ingestion pipeline shared by MOCK, WOKWI and REAL
sources. The simulator and the POST /api/telemetry endpoint both call
process_telemetry(), so every source gets identical processing."""
from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import NotFoundError
from app.models import Machine, TelemetryReading
from app.schemas import TelemetryIn
from app.services import power_events
from app.utils import utcnow

BUS_REFERENCE_MACHINE = "emergency-systems"  # its feed reflects factory bus voltage


def process_telemetry(db: Session, payload: TelemetryIn, commit: bool = True) -> TelemetryReading:
    machine = db.get(Machine, payload.machine_id)
    if machine is None:
        raise NotFoundError(f"Unknown machine '{payload.machine_id}'",
                            details={"machine_id": payload.machine_id})

    ts = payload.timestamp or utcnow()
    reading = TelemetryReading(
        machine_id=machine.id,
        timestamp=ts.replace(tzinfo=None) if ts.tzinfo else ts,
        source=payload.source.value,
        scenario=payload.scenario,
        voltage_v=payload.voltage_v,
        current_a=payload.current_a,
        motor_temperature_c=payload.motor_temperature_c,
        bearing_vibration_mm_s=payload.bearing_vibration_mm_s,
        cooling_pressure_bar=payload.cooling_pressure_bar,
    )
    db.add(reading)
    db.flush()

    # Factory power state is tracked from the reference bus feed so one
    # stopped machine (0 A, valid bus voltage) is not misread as an outage.
    if machine.id == BUS_REFERENCE_MACHINE or payload.generator_on:
        power_events.update_from_voltage(db, machine.factory_id, payload.voltage_v,
                                         generator_on=payload.generator_on,
                                         at=reading.timestamp)

    _trim_history(db, machine.id)
    if commit:
        db.commit()
    return reading


def _trim_history(db: Session, machine_id: str) -> None:
    cap = get_settings().simulator.history_cap_per_machine
    count = db.execute(
        select(func.count()).select_from(TelemetryReading)
        .where(TelemetryReading.machine_id == machine_id)).scalar_one()
    if count > cap + 200:  # trim in batches, not on every insert
        cutoff_id = db.execute(
            select(TelemetryReading.id)
            .where(TelemetryReading.machine_id == machine_id)
            .order_by(TelemetryReading.id.desc())
            .offset(cap).limit(1)).scalar_one()
        db.execute(delete(TelemetryReading)
                   .where(TelemetryReading.machine_id == machine_id,
                          TelemetryReading.id <= cutoff_id))
