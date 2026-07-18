"""UPS (battery bridge) — carries the factory load the instant the grid drops,
until the generator comes online and takes over. Battery state-of-charge is
stored in the asset's ``fuel_level_percent`` field (0–100 %)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Machine, PowerAsset


def get_ups(db: Session) -> PowerAsset | None:
    return db.get(PowerAsset, get_settings().ups.asset_id)


def is_bridging(ups: PowerAsset | None) -> bool:
    return ups is not None and ups.status == "ON_BATTERY"


def advance(db: Session, ups: PowerAsset | None, grid_ok: bool, gen_supplying: bool,
            locked_out: set[str], dt_s: float, at) -> bool:
    """Advance the UPS one tick. Returns True while it is carrying the load.

    Bridges only when the grid is down and the generator is not yet supplying;
    recharges whenever grid or generator power is present.
    """
    cfg = get_settings().ups
    if ups is None:
        return False
    soc = ups.fuel_level_percent if ups.fuel_level_percent is not None else 100.0
    bridge = (not grid_ok) and (not gen_supplying) and soc > cfg.min_soc_to_bridge_pct
    online = False

    if bridge:
        load = float(sum(m.rated_power_kw for m in db.execute(select(Machine)).scalars()
                         if m.id not in locked_out))
        soc = max(0.0, soc - 100.0 * (load * dt_s / 3600.0) / cfg.capacity_kwh)
        online = soc > 0.0
        ups.status = "ON_BATTERY" if online else "DEPLETED"
        ups.voltage_v = round(cfg.nominal_voltage_v - 2.0, 1) if online else 0.0
        ups.current_load_kw = round(load, 1) if online else 0.0
    else:
        if grid_ok or gen_supplying:
            soc = min(100.0, soc + cfg.recharge_pct_per_min / 60.0 * dt_s)
            ups.status = "STANDBY" if soc >= 99.9 else "CHARGING"
        elif soc <= cfg.min_soc_to_bridge_pct:
            ups.status = "DEPLETED"
        ups.voltage_v = 0.0
        ups.current_load_kw = 0.0

    ups.fuel_level_percent = round(soc, 1)
    ups.available = soc > cfg.min_soc_to_bridge_pct
    if at is not None:
        ups.last_seen_at = at.replace(tzinfo=None)
    return online
