"""Phase 9 — factory-level power event state machine.

Driven by incoming telemetry voltage (bus voltage) plus an optional
`generator_on` hint. Events are persisted with start/end/duration/severity
and the machines affected at event start.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Machine, PowerEvent
from app.utils import as_utc, utcnow

SAG_VOLTAGE_V = 340.0
BROWNOUT_VOLTAGE_V = 300.0
RESTORED_HOLD_S = 30.0  # POWER_RESTORED stays "active" this long after recovery

_SEVERITY = {
    "VOLTAGE_SAG": "MEDIUM",
    "BROWNOUT": "HIGH",
    "OUTAGE": "CRITICAL",
    "GENERATOR_MODE": "HIGH",
    "POWER_RESTORED": "LOW",
}


def active_event(db: Session, factory_id: str) -> PowerEvent | None:
    stmt = (select(PowerEvent)
            .where(PowerEvent.factory_id == factory_id, PowerEvent.ended_at.is_(None))
            .order_by(PowerEvent.id.desc()))
    return db.execute(stmt).scalars().first()


def list_events(db: Session, factory_id: str, limit: int = 50) -> list[PowerEvent]:
    stmt = (select(PowerEvent)
            .where(PowerEvent.factory_id == factory_id)
            .order_by(PowerEvent.id.desc())
            .limit(limit))
    return list(db.execute(stmt).scalars())


def recent_event_types(db: Session, factory_id: str, window_s: int) -> set[str]:
    """Event types that started within the window or are still open."""
    cutoff = utcnow().timestamp() - window_s
    types: set[str] = set()
    for ev in list_events(db, factory_id, limit=30):
        started = as_utc(ev.started_at)
        if ev.ended_at is None or (started and started.timestamp() >= cutoff):
            types.add(ev.event_type)
        ended = as_utc(ev.ended_at)
        if ended and ended.timestamp() >= cutoff:
            types.add(ev.event_type)
    return types


def _classify(voltage: float, generator_on: bool) -> str:
    thresholds = get_settings().rules
    if generator_on:
        return "GENERATOR_MODE"
    if voltage <= thresholds.outage_voltage_v:
        return "OUTAGE"
    if voltage < BROWNOUT_VOLTAGE_V:
        return "BROWNOUT"
    if voltage < SAG_VOLTAGE_V:
        return "VOLTAGE_SAG"
    return "NORMAL"


def _close(db: Session, event: PowerEvent, at: datetime) -> None:
    event.ended_at = at.replace(tzinfo=None)
    started = as_utc(event.started_at)
    event.duration_s = max(0.0, at.timestamp() - started.timestamp())


def _open(db: Session, factory_id: str, event_type: str, voltage: float,
          at: datetime) -> PowerEvent:
    machine_ids = [m.id for m in db.execute(
        select(Machine).where(Machine.factory_id == factory_id)).scalars()]
    event = PowerEvent(
        factory_id=factory_id,
        event_type=event_type,
        severity=_SEVERITY.get(event_type, "MEDIUM"),
        started_at=at.replace(tzinfo=None),
        min_voltage_v=voltage,
        affected_machine_ids=machine_ids,
    )
    db.add(event)
    db.flush()
    return event


def update_from_voltage(db: Session, factory_id: str, voltage: float,
                        generator_on: bool = False,
                        at: datetime | None = None) -> PowerEvent | None:
    """Advance the state machine with a new bus-voltage sample.

    `at` is the sample's telemetry timestamp; event start/end/duration follow
    telemetry time so synchronously-stepped simulations produce real durations.
    """
    at = as_utc(at) or utcnow()
    state = _classify(voltage, generator_on)
    current = active_event(db, factory_id)

    if current is not None:
        if current.event_type == state:
            if current.min_voltage_v is None or voltage < current.min_voltage_v:
                current.min_voltage_v = voltage
            return current
        if current.event_type == "POWER_RESTORED" and state == "NORMAL":
            started = as_utc(current.started_at)
            if at.timestamp() - started.timestamp() < RESTORED_HOLD_S:
                return current
        _close(db, current, at)
        was_disturbance = current.event_type in ("OUTAGE", "BROWNOUT", "VOLTAGE_SAG",
                                                 "GENERATOR_MODE")
        if state == "NORMAL":
            if was_disturbance:
                return _open(db, factory_id, "POWER_RESTORED", voltage, at)
            return None
        return _open(db, factory_id, state, voltage, at)

    if state != "NORMAL":
        return _open(db, factory_id, state, voltage, at)
    return None


def current_state(db: Session, factory_id: str) -> str:
    event = active_event(db, factory_id)
    return event.event_type if event else "NORMAL"
