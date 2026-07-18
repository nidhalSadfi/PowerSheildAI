from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import schemas
from app.database import get_db
from app.seed import FACTORY_ID
from app.services import power_events, power_source, telemetry_store
from app.services.ingestion import BUS_REFERENCE_MACHINE
from app.utils import utcnow

router = APIRouter(prefix="/power", tags=["power"])


@router.get("/source", response_model=schemas.PowerSourceOut)
def current_power_source(db: Session = Depends(get_db)):
    return schemas.PowerSourceOut(**power_source.source_snapshot(db, FACTORY_ID))


@router.get("/current", response_model=schemas.PowerStatusOut)
def current_power(db: Session = Depends(get_db)):
    event = power_events.active_event(db, FACTORY_ID)
    bus = telemetry_store.latest_reading(db, BUS_REFERENCE_MACHINE)
    return schemas.PowerStatusOut(
        factory_id=FACTORY_ID,
        state=event.event_type if event else "NORMAL",
        active_event=schemas.PowerEventOut.model_validate(event) if event else None,
        bus_voltage_v=bus.voltage_v if bus else None,
        timestamp=utcnow(),
    )


@router.get("/events", response_model=list[schemas.PowerEventOut])
def list_power_events(db: Session = Depends(get_db),
                      limit: int = Query(default=50, ge=1, le=500)):
    return power_events.list_events(db, FACTORY_ID, limit)
