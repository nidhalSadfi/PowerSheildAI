from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import schemas
from app.database import get_db
from app.seed import FACTORY_ID
from app.services import recommendations as rec_service
from app.services.allocation import calculate_recovery_plan, latest_plan
from app.services.financial import compute_financial_impact

router = APIRouter(prefix="/recovery", tags=["recovery"])


@router.post("/calculate", response_model=schemas.RecoveryPlanOut)
def calculate(db: Session = Depends(get_db)):
    plan = calculate_recovery_plan(db, FACTORY_ID)
    rec_service.generate_from_plan(db, plan)
    return schemas.RecoveryPlanOut(**plan.as_dict())


@router.get("/current", response_model=schemas.RecoveryPlanOut | None)
def current(db: Session = Depends(get_db)):
    plan = latest_plan(db, FACTORY_ID)
    return schemas.RecoveryPlanOut(**plan) if plan else None


@router.get("/financial-impact", response_model=schemas.FinancialImpactOut)
def financial_impact(db: Session = Depends(get_db)):
    impact = compute_financial_impact(db, FACTORY_ID)
    return schemas.FinancialImpactOut(**impact.__dict__)
