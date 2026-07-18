from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models, schemas
from app.ai.inference import get_model
from app.config import get_settings
from app.database import get_db
from app.errors import NotFoundError
from app.services import telemetry_store
from app.services.health import compute_machine_health
from app.services.restart_risk import assess_restart_risk
from app.services.rules import TrendInputs, evaluate_rules
from app.services.trends import compute_trends
from app.utils import as_utc

router = APIRouter(tags=["machines"])


def _get_machine(db: Session, machine_id: str) -> models.Machine:
    machine = db.get(models.Machine, machine_id)
    if machine is None:
        raise NotFoundError(f"Unknown machine '{machine_id}'")
    return machine


@router.get("/machines", response_model=list[schemas.MachineOut])
def list_machines(db: Session = Depends(get_db)):
    return list(db.execute(select(models.Machine)).scalars())


@router.get("/machines/{machine_id}", response_model=schemas.MachineOut)
def get_machine(machine_id: str, db: Session = Depends(get_db)):
    return _get_machine(db, machine_id)


@router.get("/machines/{machine_id}/components", response_model=list[schemas.ComponentOut])
def get_components(machine_id: str, db: Session = Depends(get_db)):
    return _get_machine(db, machine_id).components


@router.get("/machines/{machine_id}/telemetry/latest", response_model=schemas.TelemetryOut | None)
def latest_telemetry(machine_id: str, db: Session = Depends(get_db)):
    _get_machine(db, machine_id)
    return telemetry_store.latest_reading(db, machine_id)


@router.get("/machines/{machine_id}/telemetry/history", response_model=list[schemas.TelemetryOut])
def telemetry_history(machine_id: str, db: Session = Depends(get_db),
                      limit: int = Query(default=None, ge=1, le=2000)):
    _get_machine(db, machine_id)
    limit = limit or get_settings().telemetry_history_default_limit
    return telemetry_store.recent_readings(db, machine_id, limit)


@router.get("/machines/{machine_id}/anomaly", response_model=schemas.AnomalyOut)
def machine_anomaly(machine_id: str, db: Session = Depends(get_db)):
    _get_machine(db, machine_id)
    model = get_model()
    if model is None:
        return schemas.AnomalyOut(machine_id=machine_id, model_available=False,
                                  status="MODEL_UNAVAILABLE")
    running = telemetry_store.recent_running_readings(db, machine_id, 1)
    if not running:
        return schemas.AnomalyOut(machine_id=machine_id, model_available=True,
                                  status="NO_TELEMETRY", model_version=model.version)
    flag, score = model.score_reading(running[-1])
    return schemas.AnomalyOut(
        machine_id=machine_id, model_available=True, status="OK",
        is_anomaly=flag, anomaly_score=round(score, 3),
        model_version=model.version, timestamp=as_utc(running[-1].timestamp),
    )


@router.get("/machines/{machine_id}/trends", response_model=schemas.TrendsOut)
def machine_trends(machine_id: str, db: Session = Depends(get_db)):
    _get_machine(db, machine_id)
    report = compute_trends(db, machine_id)
    return schemas.TrendsOut(**report.__dict__)


@router.get("/machines/{machine_id}/rules", response_model=list[schemas.RuleResultOut])
def machine_rules(machine_id: str, db: Session = Depends(get_db)):
    """Rules triggered by the latest reading (plus trend-based rules)."""
    _get_machine(db, machine_id)
    reading = telemetry_store.latest_reading(db, machine_id)
    if reading is None:
        return []
    trend = compute_trends(db, machine_id)
    results = evaluate_rules(reading, get_settings().rules,
                             TrendInputs(trend.vibration_slope_per_s,
                                         trend.temperature_slope_per_s))
    return [schemas.RuleResultOut(**r.as_dict()) for r in results]


def _health_out(mh) -> schemas.MachineHealthOut:
    return schemas.MachineHealthOut(
        machine_id=mh.machine_id, score=mh.score, status=mh.status,
        penalties=[schemas.HealthPenalty(code=p.code, points=p.points) for p in mh.penalties],
        limiting_component=mh.limiting_component, reason_codes=mh.reason_codes,
        components=[schemas.ComponentHealthOut(
            component_id=c.component_id, name=c.name, component_type=c.component_type,
            score=round(c.score, 1), status=c.status,
            penalties=[schemas.HealthPenalty(code=p.code, points=p.points) for p in c.penalties],
            reason_codes=c.reason_codes,
        ) for c in mh.components],
        timestamp=mh.timestamp,
    )


@router.get("/machines/{machine_id}/health", response_model=schemas.MachineHealthOut)
def machine_health(machine_id: str, db: Session = Depends(get_db)):
    return _health_out(compute_machine_health(db, machine_id))


@router.get("/components/{component_id}/health", response_model=schemas.ComponentHealthOut)
def component_health_endpoint(component_id: str, db: Session = Depends(get_db)):
    from app.services.health import component_health

    ch = component_health(db, component_id)
    return schemas.ComponentHealthOut(
        component_id=ch.component_id, name=ch.name, component_type=ch.component_type,
        score=round(ch.score, 1), status=ch.status,
        penalties=[schemas.HealthPenalty(code=p.code, points=p.points) for p in ch.penalties],
        reason_codes=ch.reason_codes,
    )


@router.get("/machines/{machine_id}/restart-risk", response_model=schemas.RestartRiskOut)
def machine_restart_risk(machine_id: str, db: Session = Depends(get_db)):
    _get_machine(db, machine_id)
    risk = assess_restart_risk(db, machine_id)
    return schemas.RestartRiskOut(**risk.__dict__)
