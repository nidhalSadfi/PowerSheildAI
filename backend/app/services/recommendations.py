"""Phase 12 — structured recommendations derived from computed results.

Recommendations are generated from the recovery plan and restart-risk
assessments — never hard-coded independently of computed values, and no LLM
is involved.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import NotFoundError
from app.models import Recommendation
from app.services.allocation import RecoveryPlanResult
from app.utils import utcnow

_DECISION_META = {
    # decision_code -> (severity, consequence_code, action_code, priority)
    "BLOCKED": ("CRITICAL", "RISK_OF_CATASTROPHIC_FAILURE", "DO_NOT_START", 1),
    "INSPECTION_REQUIRED": ("HIGH", "RISK_OF_BEARING_FAILURE_ON_RESTART",
                            "SCHEDULE_BEARING_INSPECTION", 2),
    "RESTART_WITH_MONITORING": ("MEDIUM", "POSSIBLE_ACCELERATED_WEAR",
                                "START_WITH_CLOSE_MONITORING", 3),
    "SAFE_TO_RESTART": ("LOW", None, "START_NORMALLY", 5),
}


def generate_from_plan(db: Session, plan: RecoveryPlanResult) -> list[Recommendation]:
    created: list[Recommendation] = []
    if plan.status == "NO_BACKUP_POWER_AVAILABLE":
        for i, action in enumerate(plan.emergency_action_codes, start=1):
            rec = _upsert(db, plan.factory_id, None, "EMERGENCY_ACTION", "CRITICAL",
                          plan.reason_codes, "NO_BACKUP_POWER_AVAILABLE", action, i)
            if rec is not None:
                created.append(rec)
        db.commit()
        return created

    entries = [*plan.rejected, *plan.selected, *plan.delayed]
    for entry in entries:
        decision = entry.decision_code
        if entry in plan.delayed:
            decision = "DELAY_START"
        severity, consequence, action, priority = _DECISION_META.get(
            entry.decision_code, ("LOW", None, "START_NORMALLY", 5))
        if entry in plan.delayed:
            severity, consequence, action, priority = (
                "MEDIUM", "PRODUCTION_DELAY", "DELAY_UNTIL_CAPACITY_AVAILABLE", 4)

        reason_codes = [*entry.reason_codes, *entry.dependency_warnings]
        rec = _upsert(db, plan.factory_id, entry.machine_id, decision, severity,
                      reason_codes, consequence, action, priority)
        if rec is not None:
            created.append(rec)
    db.commit()
    return created


def _upsert(db: Session, factory_id: str, machine_id: str | None, decision: str,
            severity: str, reason_codes: list[str], consequence: str | None,
            action: str, priority: int) -> Recommendation | None:
    existing = db.execute(
        select(Recommendation).where(
            Recommendation.factory_id == factory_id,
            Recommendation.machine_id == machine_id,
            Recommendation.decision_code == decision,
            Recommendation.action_code == action,
            Recommendation.status == "PROPOSED",
        )).scalars().first()
    if existing is not None:
        existing.reason_codes = reason_codes
        existing.severity = severity
        return None
    rec = Recommendation(
        factory_id=factory_id, machine_id=machine_id, decision_code=decision,
        severity=severity, reason_codes=reason_codes, consequence_code=consequence,
        action_code=action, priority=priority, status="PROPOSED",
    )
    db.add(rec)
    db.flush()
    return rec


def list_recommendations(db: Session, factory_id: str = "factory-1",
                         include_acknowledged: bool = False,
                         limit: int = 50) -> list[Recommendation]:
    stmt = select(Recommendation).where(Recommendation.factory_id == factory_id)
    if not include_acknowledged:
        stmt = stmt.where(Recommendation.status == "PROPOSED")
    stmt = stmt.order_by(Recommendation.priority.asc(),
                         Recommendation.id.desc()).limit(limit)
    return list(db.execute(stmt).scalars())


def acknowledge(db: Session, recommendation_id: int) -> Recommendation:
    return set_status(db, recommendation_id, "ACKNOWLEDGED")


def set_status(db: Session, recommendation_id: int, status: str) -> Recommendation:
    rec = db.get(Recommendation, recommendation_id)
    if rec is None:
        raise NotFoundError(f"Unknown recommendation {recommendation_id}")
    rec.status = status
    if status in ("ACKNOWLEDGED", "APPLIED_EXTERNALLY"):
        rec.acknowledged = True
        rec.acknowledged_at = utcnow().replace(tzinfo=None)
    db.commit()
    return rec
