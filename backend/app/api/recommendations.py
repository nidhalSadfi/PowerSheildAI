from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import schemas
from app.database import get_db
from app.seed import FACTORY_ID
from app.services import recommendations as rec_service

router = APIRouter(tags=["recommendations"])


@router.get("/recommendations", response_model=list[schemas.RecommendationOut])
def list_recommendations(db: Session = Depends(get_db),
                         include_acknowledged: bool = Query(default=False)):
    return rec_service.list_recommendations(db, FACTORY_ID,
                                            include_acknowledged=include_acknowledged)


@router.post("/recommendations/{recommendation_id}/acknowledge",
             response_model=schemas.RecommendationOut)
def acknowledge(recommendation_id: int, db: Session = Depends(get_db)):
    return rec_service.acknowledge(db, recommendation_id)


@router.post("/recommendations/{recommendation_id}/status",
             response_model=schemas.RecommendationOut)
def set_status(recommendation_id: int, payload: schemas.RecommendationStatusIn,
               db: Session = Depends(get_db)):
    return rec_service.set_status(db, recommendation_id, payload.status)
