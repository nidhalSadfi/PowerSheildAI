from fastapi import APIRouter

from app.ai.inference import get_model
from app.config import get_settings
from app.utils import utcnow

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict:
    model = get_model()
    return {
        "status": "ok",
        "app": get_settings().app_name,
        "model_available": model is not None,
        "model_version": model.version if model else None,
        "timestamp": utcnow(),
    }
