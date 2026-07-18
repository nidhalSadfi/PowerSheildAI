"""PowerShield AI backend — decision-support platform for predictive
maintenance and safe recovery after power disturbances.

This application is decision support only; it does not control real
industrial equipment.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import api_router
from app.config import get_settings
from app.database import SessionLocal, init_db
from app.errors import register_error_handlers
from app.seed import seed
from app.services.simulator import simulator


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed(db)
    simulator.ensure_loop(SessionLocal)
    yield
    await simulator.stop_loop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
