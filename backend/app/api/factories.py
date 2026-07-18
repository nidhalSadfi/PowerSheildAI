from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models, schemas
from app.database import get_db
from app.errors import NotFoundError

router = APIRouter(tags=["factories"])


@router.get("/factories", response_model=list[schemas.FactoryOut])
def list_factories(db: Session = Depends(get_db)):
    return list(db.execute(select(models.Factory)).scalars())


@router.get("/factories/{factory_id}", response_model=schemas.FactoryOut)
def get_factory(factory_id: str, db: Session = Depends(get_db)):
    factory = db.get(models.Factory, factory_id)
    if factory is None:
        raise NotFoundError(f"Unknown factory '{factory_id}'")
    return factory
