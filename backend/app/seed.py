"""Seed data for the Smart Cold Chain Factory demo."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app import models
from app.database import SessionLocal, init_db

FACTORY_ID = "factory-1"
COMPRESSOR_B_ID = "compressor-b"

MACHINES = [
    # id, name, type, kW, priority, essential, depends_on, fallback_depends_on
    ("emergency-systems", "Emergency Systems", "emergency", 25.0, 10, True, None, None),
    ("compressor-a", "Compressor A", "compressor", 65.0, 10, False, None, None),
    ("compressor-b", "Compressor B", "compressor", 65.0, 9, False, None, None),
    ("cold-storage-a", "Cold Storage A", "cold_storage", 45.0, 10, False, "compressor-a", None),
    ("cold-storage-b", "Cold Storage B", "cold_storage", 45.0, 9, False, "compressor-b", "compressor-a"),
    ("packaging-line", "Packaging Line", "packaging", 60.0, 4, False, None, None),
]

COMPRESSOR_COMPONENTS = [
    ("motor", "Motor", "MOTOR"),
    ("bearing", "Bearing", "BEARING"),
    ("cooling-circuit", "Cooling Circuit", "COOLING_CIRCUIT"),
    ("pressure-circuit", "Pressure Circuit", "PRESSURE_CIRCUIT"),
]


GRID_ASSET_ID = "grid-main"
GENERATOR_ASSET_ID = "generator-main"
UPS_ASSET_ID = "ups-main"


def _seed_power_assets(db: Session) -> None:
    """Idempotent: adds the two power assets even to pre-existing databases."""
    if db.get(models.PowerAsset, GRID_ASSET_ID) is None:
        db.add(models.PowerAsset(
            id=GRID_ASSET_ID, factory_id=FACTORY_ID, name="Main Grid",
            asset_type="GRID", status="AVAILABLE", available=True,
            voltage_v=400.0, frequency_hz=50.0,
        ))
    if db.get(models.PowerAsset, GENERATOR_ASSET_ID) is None:
        db.add(models.PowerAsset(
            id=GENERATOR_ASSET_ID, factory_id=FACTORY_ID, name="Backup Generator",
            asset_type="GENERATOR", status="STANDBY", available=True,
            rated_power_kw=180.0, current_load_kw=0.0,
            fuel_level_percent=85.0, coolant_temperature_c=24.0,
            oil_pressure_bar=0.0, battery_voltage_v=25.6,
            runtime_hours=126.4, health_score=100.0,
        ))
    if db.get(models.PowerAsset, UPS_ASSET_ID) is None:
        db.add(models.PowerAsset(
            id=UPS_ASSET_ID, factory_id=FACTORY_ID, name="UPS (Battery Bridge)",
            asset_type="UPS", status="STANDBY", available=True,
            voltage_v=0.0, frequency_hz=50.0, rated_power_kw=320.0,
            current_load_kw=0.0, fuel_level_percent=100.0))  # fuel_level_percent = battery SoC %
    if db.get(models.PowerSourceStatus, FACTORY_ID) is None:
        db.add(models.PowerSourceStatus(factory_id=FACTORY_ID, active_source="GRID"))


def seed(db: Session) -> None:
    if db.get(models.Factory, FACTORY_ID):
        _seed_power_assets(db)
        db.commit()
        return

    db.add(models.Factory(
        id=FACTORY_ID,
        name="Smart Cold Chain Factory",
        industry="Food and Pharmaceutical Storage",
        nominal_voltage_v=400.0,
        generator_capacity_kw=180.0,
        currency="TND",
    ))

    for mid, name, mtype, kw, prio, essential, dep, fallback in MACHINES:
        db.add(models.Machine(
            id=mid, factory_id=FACTORY_ID, name=name, machine_type=mtype,
            rated_power_kw=kw, priority=prio, essential=essential,
            depends_on_id=dep, fallback_depends_on_id=fallback,
        ))

    for mid in ("compressor-a", "compressor-b"):
        for cid, cname, ctype in COMPRESSOR_COMPONENTS:
            db.add(models.Component(
                id=f"{mid}-{cid}", machine_id=mid, name=cname, component_type=ctype,
            ))

    _seed_power_assets(db)
    db.commit()


def main() -> None:
    init_db()
    with SessionLocal() as db:
        seed(db)
    print("Seed complete.")


if __name__ == "__main__":
    main()
