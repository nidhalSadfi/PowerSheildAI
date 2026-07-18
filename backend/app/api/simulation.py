from fastapi import APIRouter, Depends
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import get_db
from app.services.simulator import simulator

router = APIRouter(prefix="/simulation", tags=["simulation"])


def _status() -> schemas.SimulationStatusOut:
    return schemas.SimulationStatusOut(**simulator.status())


@router.get("/status", response_model=schemas.SimulationStatusOut)
def status():
    return _status()


@router.post("/start", response_model=schemas.SimulationStatusOut)
def start(payload: schemas.SimulationStartIn | None = None):
    payload = payload or schemas.SimulationStartIn()
    simulator.start(payload.scenario, payload.speed)
    return _status()


@router.post("/pause", response_model=schemas.SimulationStatusOut)
def pause():
    simulator.pause()
    return _status()


@router.post("/reset", response_model=schemas.SimulationStatusOut)
def reset(db: Session = Depends(get_db)):
    """Full demo reset: simulator state and all generated history."""
    for table in (models.TelemetryReading, models.PowerEvent,
                  models.Recommendation, models.RecoveryPlan,
                  models.PowerAssetTelemetry, models.Incident):
        db.execute(delete(table))
    for machine in db.query(models.Machine).all():
        machine.status = "RUNNING"
        machine.maintenance_state = "NONE"
    simulator.reset(db)
    return _status()


@router.post("/scenario", response_model=schemas.SimulationStatusOut)
def change_scenario(payload: schemas.ScenarioChangeIn):
    simulator.set_scenario(payload.scenario)
    return _status()


@router.post("/target", response_model=schemas.SimulationStatusOut)
def change_target(payload: schemas.TargetChangeIn):
    """Choose which compressor the degradation scenarios act on."""
    simulator.set_target(payload.machine_id)
    return _status()


@router.post("/speed", response_model=schemas.SimulationStatusOut)
def change_speed(payload: schemas.SpeedChangeIn):
    simulator.set_speed(payload.speed)
    return _status()
