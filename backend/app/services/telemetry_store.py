"""Query helpers shared by trends / health / anomaly services."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import TelemetryReading


def latest_reading(db: Session, machine_id: str) -> TelemetryReading | None:
    stmt = (select(TelemetryReading)
            .where(TelemetryReading.machine_id == machine_id)
            .order_by(TelemetryReading.id.desc())
            .limit(1))
    return db.execute(stmt).scalars().first()


def recent_readings(db: Session, machine_id: str, limit: int) -> list[TelemetryReading]:
    """Most recent `limit` readings, returned in chronological order."""
    stmt = (select(TelemetryReading)
            .where(TelemetryReading.machine_id == machine_id)
            .order_by(TelemetryReading.id.desc())
            .limit(limit))
    rows = list(db.execute(stmt).scalars())
    rows.reverse()
    return rows


def recent_running_readings(db: Session, machine_id: str, limit: int) -> list[TelemetryReading]:
    """Recent readings where the machine was actually running.

    Degradation assessment must survive an outage: a stopped machine reads
    ~0 vibration, which would otherwise mask a damaged bearing.
    """
    threshold = get_settings().trends.running_current_threshold_a
    stmt = (select(TelemetryReading)
            .where(TelemetryReading.machine_id == machine_id,
                   TelemetryReading.current_a >= threshold)
            .order_by(TelemetryReading.id.desc())
            .limit(limit))
    rows = list(db.execute(stmt).scalars())
    rows.reverse()
    return rows
