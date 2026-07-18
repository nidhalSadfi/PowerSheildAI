"""Phase 13 — simulated financial impact estimates.

Every figure is a configurable simulated estimate (TND) derived from the
computed restart decisions — clearly labeled, never presented as real losses.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import NotFoundError
from app.models import Factory, Machine
from app.services.restart_risk import RestartRisk, assess_restart_risk
from app.utils import utcnow

UNSAFE = {"INSPECTION_REQUIRED", "BLOCKED"}


@dataclass
class FinancialImpact:
    factory_id: str
    currency: str
    loss_without_powershield: float
    loss_with_powershield: float
    estimated_avoided_loss: float
    breakdown_without: dict[str, float]
    breakdown_with: dict[str, float]
    assumption_codes: list[str]
    timestamp: object
    is_simulated_estimate: bool = True


def compute_financial_impact(db: Session, factory_id: str = "factory-1",
                             risks: dict[str, RestartRisk] | None = None) -> FinancialImpact:
    factory = db.get(Factory, factory_id)
    if factory is None:
        raise NotFoundError(f"Unknown factory '{factory_id}'")
    cfg = get_settings().financial

    machines = list(db.execute(
        select(Machine).where(Machine.factory_id == factory_id)).scalars())
    by_id = {m.id: m for m in machines}
    risks = risks or {m.id: assess_restart_risk(db, m.id) for m in machines}

    unsafe = [m for m in machines if risks[m.id].decision_code in UNSAFE]

    without: dict[str, float] = {}
    with_ps: dict[str, float] = {}
    assumptions = ["SIMULATED_VALUES", "CONFIGURABLE_COST_MODEL"]

    for m in unsafe:
        # Without decision support the unsafe machine is restarted blind and
        # assumed to fail catastrophically.
        without["repair_cost"] = without.get("repair_cost", 0) + cfg.catastrophic_repair_cost_tnd
        without["downtime_cost"] = without.get("downtime_cost", 0) + \
            cfg.downtime_hours_without * cfg.downtime_cost_per_hour_tnd

        dependents = [d for d in machines if d.depends_on_id == m.id]
        for dep in dependents:
            if dep.machine_type == "cold_storage":
                without["product_loss"] = without.get("product_loss", 0) + \
                    cfg.product_value_cold_storage_tnd * cfg.spoilage_fraction_without
                with_ps["product_loss"] = with_ps.get("product_loss", 0) + \
                    cfg.product_value_cold_storage_tnd * cfg.spoilage_fraction_with
                if dep.fallback_depends_on_id and dep.fallback_depends_on_id in by_id:
                    with_ps["transfer_cost"] = with_ps.get("transfer_cost", 0) + \
                        cfg.transfer_cost_tnd
                    assumptions.append("LOAD_TRANSFER_TO_FALLBACK_COMPRESSOR")

        # With PowerShield: planned inspection + planned repair + short downtime.
        with_ps["inspection_cost"] = with_ps.get("inspection_cost", 0) + cfg.inspection_cost_tnd
        with_ps["repair_cost"] = with_ps.get("repair_cost", 0) + cfg.planned_repair_cost_tnd
        with_ps["downtime_cost"] = with_ps.get("downtime_cost", 0) + \
            cfg.downtime_hours_with * cfg.downtime_cost_per_hour_tnd
        assumptions.append("CATASTROPHIC_FAILURE_ASSUMED_WITHOUT_DECISION_SUPPORT")

    loss_without = round(sum(without.values()), 1)
    loss_with = round(sum(with_ps.values()), 1)

    return FinancialImpact(
        factory_id=factory_id,
        currency=factory.currency,
        loss_without_powershield=loss_without,
        loss_with_powershield=loss_with,
        estimated_avoided_loss=round(loss_without - loss_with, 1),
        breakdown_without={k: round(v, 1) for k, v in without.items()},
        breakdown_with={k: round(v, 1) for k, v in with_ps.items()},
        assumption_codes=list(dict.fromkeys(assumptions)),
        timestamp=utcnow(),
    )
