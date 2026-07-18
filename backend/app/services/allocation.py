"""Phase 11 — explainable generator capacity allocation.

Greedy priority algorithm: emergency systems first, then priority order with
producers (machines others depend on) ahead of their dependents. Safety
overrides business priority: machines whose restart decision is
INSPECTION_REQUIRED or BLOCKED are never selected. The generator capacity
limit is a hard constraint.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import NotFoundError
from app.models import Factory, Machine, RecoveryPlan
from app.services.restart_risk import RestartRisk, assess_restart_risk
from app.utils import utcnow

UNSAFE_DECISIONS = {"INSPECTION_REQUIRED", "BLOCKED"}


@dataclass
class AllocationEntry:
    machine_id: str
    machine_name: str
    rated_power_kw: float
    priority: int
    decision_code: str
    reason_codes: list[str] = field(default_factory=list)
    start_order: int | None = None
    dependency_warnings: list[str] = field(default_factory=list)


@dataclass
class RecoveryPlanResult:
    factory_id: str
    generator_capacity_kw: float
    used_capacity_kw: float
    remaining_capacity_kw: float
    selected: list[AllocationEntry]
    delayed: list[AllocationEntry]
    rejected: list[AllocationEntry]
    dependency_warnings: list[str]
    reason_codes: list[str]
    timestamp: str
    status: str = "OK"  # OK | NO_BACKUP_POWER_AVAILABLE
    emergency_action_codes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def _generator_gate_problems(db: Session) -> list[str]:
    """Phase 12 — reasons the generator cannot carry the recovery, if any."""
    from app.services import generator as gen_service
    from app.services.generator_rules import generator_health

    cfg = get_settings().generator
    gen = gen_service.get_generator(db)
    if gen is None or not gen.available or gen.status == "UNAVAILABLE":
        return ["GENERATOR_UNAVAILABLE"]
    if gen.status not in ("RUNNING", "OVERLOADED"):
        return ["GENERATOR_NOT_RUNNING"]
    problems: list[str] = []
    if not gen_service.output_stable(gen):
        problems.append("GENERATOR_OUTPUT_UNSTABLE")
    health, _ = generator_health(gen)
    if health < cfg.health_critical_below:
        problems.append("GENERATOR_HEALTH_CRITICAL")
    if (gen.fuel_level_percent or 0.0) < cfg.allocation_min_fuel_pct:
        problems.append("FUEL_BELOW_REQUIRED")
    return problems


def _emergency_plan(db: Session, factory_id: str, capacity: float,
                    problems: list[str], persist: bool) -> RecoveryPlanResult:
    from app.services.auto_recovery import EMERGENCY_ACTION_CODES

    result = RecoveryPlanResult(
        factory_id=factory_id,
        generator_capacity_kw=capacity,
        used_capacity_kw=0.0,
        remaining_capacity_kw=0.0,
        selected=[], delayed=[], rejected=[],
        dependency_warnings=[],
        reason_codes=problems,
        timestamp=utcnow().isoformat(),
        status="NO_BACKUP_POWER_AVAILABLE",
        emergency_action_codes=list(EMERGENCY_ACTION_CODES),
    )
    if persist:
        db.add(RecoveryPlan(factory_id=factory_id, plan_json=json.dumps(result.as_dict())))
        db.commit()
    return result


def _sort_key(machine: Machine, has_dependents: bool) -> tuple:
    return (
        0 if machine.essential else 1,  # essential loads (emergency systems) always first
        -machine.priority,
        0 if has_dependents else 1,  # producers before their dependents
        machine.rated_power_kw,
        machine.id,
    )


def calculate_recovery_plan(db: Session, factory_id: str = "factory-1",
                            risks: dict[str, RestartRisk] | None = None,
                            persist: bool = True) -> RecoveryPlanResult:
    factory = db.get(Factory, factory_id)
    if factory is None:
        raise NotFoundError(f"Unknown factory '{factory_id}'")

    from app.services import generator as gen_service
    from app.services import power_source

    capacity = factory.generator_capacity_kw
    gen = gen_service.get_generator(db)
    if gen is not None and gen.rated_power_kw:
        capacity = min(capacity, gen.rated_power_kw)

    # Phase 12 gates apply when the grid is actually unavailable — i.e. the
    # generator must genuinely carry the load. With the grid up this remains a
    # planning exercise using generator capacity.
    grid = power_source.get_grid(db)
    grid_available = bool(grid.available) if grid is not None else True
    if not grid_available:
        problems = _generator_gate_problems(db)
        if problems:
            return _emergency_plan(db, factory_id, capacity, problems, persist)

    machines = list(db.execute(
        select(Machine).where(Machine.factory_id == factory_id)).scalars())
    risks = risks or {m.id: assess_restart_risk(db, m.id) for m in machines}

    dependents = {m.depends_on_id for m in machines if m.depends_on_id}
    ordered = sorted(machines, key=lambda m: _sort_key(m, m.id in dependents))

    used = 0.0
    selected: list[AllocationEntry] = []
    delayed: list[AllocationEntry] = []
    rejected: list[AllocationEntry] = []
    plan_warnings: list[str] = []
    selected_ids: set[str] = set()
    order = 0

    for m in ordered:
        risk = risks[m.id]
        entry = AllocationEntry(
            machine_id=m.id, machine_name=m.name,
            rated_power_kw=m.rated_power_kw, priority=m.priority,
            decision_code=risk.decision_code,
        )

        if risk.decision_code in UNSAFE_DECISIONS:
            entry.reason_codes = ["SAFETY_OVERRIDES_PRIORITY", *risk.reason_codes[:4]]
            rejected.append(entry)
            continue

        # dependency check
        dep_ok = True
        if m.depends_on_id and m.depends_on_id not in selected_ids:
            fallback = m.fallback_depends_on_id
            if fallback and fallback in selected_ids:
                warning = "DEPENDENCY_FALLBACK_ACTIVE"
                entry.dependency_warnings = [warning, "REDUCED_COOLING_CAPACITY"]
                plan_warnings.append(f"{m.id}:{warning}")
                entry.reason_codes.append("FALLBACK_DEPENDENCY_USED")
            else:
                dep_ok = False
                entry.reason_codes = ["DEPENDENCY_UNAVAILABLE"]

        if not dep_ok:
            delayed.append(entry)
            continue

        if used + m.rated_power_kw <= capacity:
            used += m.rated_power_kw
            order += 1
            entry.start_order = order
            if not entry.reason_codes:
                entry.reason_codes = ["PRIORITY_SELECTED"]
            selected.append(entry)
            selected_ids.add(m.id)
        else:
            entry.reason_codes = ["INSUFFICIENT_GENERATOR_CAPACITY"]
            delayed.append(entry)

    reason_codes = ["GENERATOR_CAPACITY_LIMIT_RESPECTED"]
    if rejected:
        reason_codes.append("UNSAFE_MACHINES_EXCLUDED")
    if delayed:
        reason_codes.append("LOW_PRIORITY_LOADS_DELAYED")

    result = RecoveryPlanResult(
        factory_id=factory_id,
        generator_capacity_kw=capacity,
        used_capacity_kw=round(used, 1),
        remaining_capacity_kw=round(capacity - used, 1),
        selected=selected,
        delayed=delayed,
        rejected=rejected,
        dependency_warnings=plan_warnings,
        reason_codes=reason_codes,
        timestamp=utcnow().isoformat(),
    )

    if persist:
        db.add(RecoveryPlan(factory_id=factory_id, plan_json=json.dumps(result.as_dict())))
        db.commit()
    return result


def latest_plan(db: Session, factory_id: str = "factory-1") -> dict | None:
    row = db.execute(
        select(RecoveryPlan).where(RecoveryPlan.factory_id == factory_id)
        .order_by(RecoveryPlan.id.desc()).limit(1)).scalars().first()
    return json.loads(row.plan_json) if row else None
