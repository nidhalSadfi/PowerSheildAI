from fastapi import APIRouter

from app.api import (factories, incidents, machines, power, power_assets,
                     recommendations, recovery, reports, simulation, system, telemetry)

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
api_router.include_router(incidents.router)
api_router.include_router(reports.router)
