from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import schemas
from app.database import get_db
from app.services import ingestion

router = APIRouter(tags=["telemetry"])


@router.post("/telemetry", response_model=schemas.TelemetryOut, status_code=201)
def ingest_telemetry(payload: schemas.TelemetryIn, db: Session = Depends(get_db)):
    """Single ingestion endpoint shared by MOCK, WOKWI and REAL sources."""
    return ingestion.process_telemetry(db, payload)
