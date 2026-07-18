"""Phase 7 — automatic recovery *analysis* (decision support only).

When AUTO_RECOVERY_ANALYSIS is enabled the simulator invokes this after the
power source settles on the generator (or when no backup power exists). It
computes restart risk, allocation, the recovery plan and recommendations —
advice only. It never marks a machine RUNNING as though PowerShield had
physically restarted it (AUTO_EQUIPMENT_CONTROL is False and unused by design).
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.config import get_settings
from app.services import recommendations as rec_service
from app.services.allocation import calculate_recovery_plan

EMERGENCY_ACTION_CODES = [
    "PROTECT_PERSONNEL",
    "PRESERVE_MONITORING_ON_BATTERY",
    "PREPARE_PRODUCT_TRANSFER",
    "CONTACT_ELECTRICAL_MAINTENANCE",
]


def run_analysis(db: Session, factory_id: str) -> None:
    """Compute plan + recommendations for the current situation. Idempotent
    enough for repeated calls: recommendations dedupe on active rows."""
    if not get_settings().auto_recovery_analysis:
        return
    plan = calculate_recovery_plan(db, factory_id)
    rec_service.generate_from_plan(db, plan)
