from fastapi import APIRouter

from app.api import (factories, machines, power, power_assets, recommendations,
                     recovery, simulation, system, telemetry)

api_router = APIRouter(prefix="/api")
api_router.include_router(system.router)
api_router.include_router(factories.router)
api_router.include_router(machines.router)
api_router.include_router(telemetry.router)
api_router.include_router(simulation.router)
api_router.include_router(power.router)
api_router.include_router(power_assets.router)
api_router.include_router(recovery.router)
api_router.include_router(recommendations.router)
