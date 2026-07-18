"""AI incident feed — automated root-cause reports, degradation forecasts and
the autonomous actions the engine took. Decision support: read-only history of
what the AI concluded and did in the simulation."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.database import get_db
from app.errors import NotFoundError
from app.services import incidents as inc_service
from app.services.simulator import simulator

router = APIRouter(prefix="/incidents", tags=["incidents"])


def _ser(i: models.Incident) -> dict:
    return {
        "id": i.id, "factory_id": i.factory_id, "incident_type": i.incident_type,
        "machine_id": i.machine_id, "severity": i.severity, "status": i.status,
        "title": i.title, "root_cause_code": i.root_cause_code, "summary": i.summary,
        "evidence": i.evidence, "prediction": i.prediction, "actions": i.actions,
        "prevention": i.prevention, "created_at": i.created_at,
    }


@router.get("")
def list_incidents(limit: int = 50, db: Session = Depends(get_db)):
    rows = db.execute(
        select(models.Incident)
        .order_by(models.Incident.created_at.desc(), models.Incident.id.desc())
        .limit(limit)
    ).scalars().all()
    return [_ser(i) for i in rows]


@router.get("/{incident_id}")
def get_incident(incident_id: int, db: Session = Depends(get_db)):
    i = db.get(models.Incident, incident_id)
    if i is None:
        raise NotFoundError(f"Unknown incident '{incident_id}'")
    return _ser(i)


@router.post("/forecast/{machine_id}")
def forecast(machine_id: str, db: Session = Depends(get_db)):
    """Run an on-demand degradation forecast for a machine (scenario 3)."""
    if db.get(models.Machine, machine_id) is None:
        raise NotFoundError(f"Unknown machine '{machine_id}'")
    inc = inc_service.forecast(db, machine_id, simulator)
    db.commit()
    return _ser(inc)
