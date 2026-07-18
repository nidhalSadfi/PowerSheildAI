"""Factory power-source state machine.

Active source: GRID | NONE | TRANSFER_TO_GENERATOR | GENERATOR | TRANSFER_TO_GRID.

Transfer back to the grid requires *sustained* stable grid readings
(grid_stable_duration_s) — never a single healthy voltage sample.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import PowerAsset, PowerSourceStatus
from app.seed import FACTORY_ID, GRID_ASSET_ID
from app.services import generator as gen_service
from app.utils import utcnow

TRANSFER_STATES = {"TRANSFER_TO_GENERATOR", "TRANSFER_TO_GRID"}


def get_status_row(db: Session, factory_id: str = FACTORY_ID) -> PowerSourceStatus:
    row = db.get(PowerSourceStatus, factory_id)
    if row is None:
        row = PowerSourceStatus(factory_id=factory_id, active_source="GRID")
        db.add(row)
        db.flush()
    return row


def get_grid(db: Session) -> PowerAsset | None:
    return db.get(PowerAsset, GRID_ASSET_ID)


def _transition(row: PowerSourceStatus, source: str, at: datetime) -> None:
    row.active_source = source
    row.state_elapsed_s = 0.0
    row.last_transition_at = at.replace(tzinfo=None)


def advance(db: Session, factory_id: str, grid_ok: bool, gen: PowerAsset | None,
            dt_s: float, at: datetime) -> PowerSourceStatus:
    """One simulated time step of the source state machine."""
    cfg = get_settings().power_source
    row = get_status_row(db, factory_id)
    row.state_elapsed_s += dt_s
    row.grid_stable_elapsed_s = row.grid_stable_elapsed_s + dt_s if grid_ok else 0.0
    gen_supplying = gen_service.is_supplying(gen)
    grid_stable = row.grid_stable_elapsed_s >= cfg.grid_stable_duration_s

    source = row.active_source
    if source == "GRID":
        if not grid_ok:
            _transition(row, "TRANSFER_TO_GENERATOR" if gen_supplying else "NONE", at)
    elif source == "NONE":
        if gen_supplying:
            _transition(row, "TRANSFER_TO_GENERATOR", at)
        elif grid_stable:
            _transition(row, "TRANSFER_TO_GRID", at)
    elif source == "TRANSFER_TO_GENERATOR":
        if not gen_supplying:
            _transition(row, "NONE" if not grid_ok else "GRID", at)
        elif row.state_elapsed_s >= cfg.transfer_duration_s:
            _transition(row, "GENERATOR", at)
    elif source == "GENERATOR":
        if not gen_supplying:
            _transition(row, "NONE" if not grid_ok else "TRANSFER_TO_GRID", at)
        elif grid_stable:
            _transition(row, "TRANSFER_TO_GRID", at)
    elif source == "TRANSFER_TO_GRID":
        if not grid_ok:
            _transition(row, "TRANSFER_TO_GENERATOR" if gen_supplying else "NONE", at)
        elif row.state_elapsed_s >= cfg.transfer_duration_s:
            _transition(row, "GRID", at)
            if gen is not None:
                gen_service.request_stop(gen)  # cooldown, then STANDBY
    return row


def source_snapshot(db: Session, factory_id: str = FACTORY_ID) -> dict:
    row = get_status_row(db, factory_id)
    grid = get_grid(db)
    gen = gen_service.get_generator(db)

    source = row.active_source
    if source in ("GRID", "TRANSFER_TO_GRID") and grid is not None:
        bus_v, bus_f = grid.voltage_v, grid.frequency_hz
    elif source in ("GENERATOR", "TRANSFER_TO_GENERATOR") and gen is not None:
        bus_v, bus_f = gen.voltage_v, gen.frequency_hz
    else:
        bus_v, bus_f = 0.0, 0.0

    return {
        "factory_id": factory_id,
        "active_source": source,
        "in_transfer": source in TRANSFER_STATES,
        "grid_available": bool(grid.available) if grid else False,
        "generator_available": bool(gen.available) if gen else False,
        "generator_state": gen.status if gen else "UNAVAILABLE",
        "bus_voltage_v": bus_v,
        "bus_frequency_hz": bus_f,
        "last_transition_at": row.last_transition_at,
        "timestamp": utcnow(),
    }
