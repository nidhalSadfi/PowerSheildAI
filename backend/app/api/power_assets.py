from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import get_db
from app.errors import NotFoundError
from app.services.generator import expected_state_duration
from app.services.generator_rules import evaluate_generator_rules, generator_health
from app.services.health import status_for
from app.utils import utcnow

router = APIRouter(prefix="/power-assets", tags=["power-assets"])


def _get_asset(db: Session, asset_id: str) -> models.PowerAsset:
    asset = db.get(models.PowerAsset, asset_id)
    if asset is None:
        raise NotFoundError(f"Unknown power asset '{asset_id}'")
    return asset


def _asset_out(asset: models.PowerAsset) -> schemas.PowerAssetOut:
    out = schemas.PowerAssetOut.model_validate(asset)
    if asset.asset_type == "GENERATOR":
        if asset.rated_power_kw is not None:
            out.remaining_capacity_kw = round(
                asset.rated_power_kw - (asset.current_load_kw or 0.0), 1)
        out.state_duration_s = expected_state_duration(asset)
    return out


@router.get("", response_model=list[schemas.PowerAssetOut])
def list_power_assets(db: Session = Depends(get_db)):
    assets = db.execute(select(models.PowerAsset)).scalars()
    return [_asset_out(a) for a in assets]


@router.get("/{asset_id}", response_model=schemas.PowerAssetOut)
def get_power_asset(asset_id: str, db: Session = Depends(get_db)):
    return _asset_out(_get_asset(db, asset_id))


@router.get("/{asset_id}/telemetry/latest",
            response_model=schemas.PowerAssetTelemetryOut | None)
def latest_asset_telemetry(asset_id: str, db: Session = Depends(get_db)):
    _get_asset(db, asset_id)
    stmt = (select(models.PowerAssetTelemetry)
            .where(models.PowerAssetTelemetry.asset_id == asset_id)
            .order_by(models.PowerAssetTelemetry.id.desc()).limit(1))
    return db.execute(stmt).scalars().first()


@router.get("/{asset_id}/telemetry/history",
            response_model=list[schemas.PowerAssetTelemetryOut])
def asset_telemetry_history(asset_id: str, db: Session = Depends(get_db),
                            limit: int = Query(default=150, ge=1, le=2000)):
    _get_asset(db, asset_id)
    stmt = (select(models.PowerAssetTelemetry)
            .where(models.PowerAssetTelemetry.asset_id == asset_id)
            .order_by(models.PowerAssetTelemetry.id.desc()).limit(limit))
    rows = list(db.execute(stmt).scalars())
    rows.reverse()
    return rows


@router.get("/{asset_id}/health", response_model=schemas.GeneratorHealthOut)
def asset_health(asset_id: str, db: Session = Depends(get_db)):
    asset = _get_asset(db, asset_id)
    if asset.asset_type == "GRID":
        score = 100.0 if asset.available else 0.0
        return schemas.GeneratorHealthOut(
            asset_id=asset_id, score=score, status=status_for(score),
            penalties=[] if asset.available else
            [schemas.HealthPenalty(code="GRID_UNAVAILABLE", points=100.0)],
            reason_codes=[] if asset.available else ["GRID_UNAVAILABLE"],
            rules=[], timestamp=utcnow(),
        )
    rules = evaluate_generator_rules(asset)
    score, penalties = generator_health(asset, rules)
    asset.health_score = score
    db.commit()
    return schemas.GeneratorHealthOut(
        asset_id=asset_id, score=score, status=status_for(score),
        penalties=[schemas.HealthPenalty(code=c, points=p) for c, p in penalties],
        reason_codes=[c for c, _ in penalties],
        rules=[schemas.RuleResultOut(**r.as_dict()) for r in rules],
        timestamp=utcnow(),
    )
