"""Drive the full demo narrative against the real database.

Steps the internal simulator synchronously through the complete scenario
sequence (no waiting on wall-clock ticks), then computes the recovery plan
and recommendations. After it runs, power_events, recovery_plans and
recommendations contain real computed rows, so every dashboard page has
data before a live demo.

Usage:
    python -m app.run_demo            # run narrative, keep existing rows
    python -m app.run_demo --fresh    # clear telemetry/events/plans/recs first
"""
from __future__ import annotations

import argparse

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import models
from app.database import SessionLocal, init_db
from app.schemas import ScenarioName
from app.seed import FACTORY_ID, seed
from app.services import recommendations as rec_service
from app.services.allocation import calculate_recovery_plan
from app.services.simulator import simulator

# (scenario, ticks) — mirrors the e2e demo test narrative
NARRATIVE: list[tuple[ScenarioName, int]] = [
    (ScenarioName.NORMAL, 30),
    (ScenarioName.EARLY_BEARING_DEGRADATION, 80),
    (ScenarioName.ADVANCED_BEARING_DEGRADATION, 40),
    (ScenarioName.UNDERVOLTAGE, 20),
    (ScenarioName.OUTAGE, 10),
    (ScenarioName.POWER_RESTORED, 2),
    (ScenarioName.GENERATOR_MODE, 5),
]


def _clear_generated_rows(db: Session) -> None:
    for table in (models.TelemetryReading, models.PowerEvent,
                  models.RecoveryPlan, models.Recommendation):
        db.execute(delete(table))
    db.commit()


def run_demo(db: Session, fresh: bool = False) -> None:
    if fresh:
        _clear_generated_rows(db)

    simulator._reset_state()
    for scenario, ticks in NARRATIVE:
        simulator.set_scenario(scenario)
        for _ in range(ticks):
            simulator.tick(db)
        print(f"  {scenario.value}: {ticks} ticks "
              f"(degradation={simulator.degradation_level:.2f})")

    plan = calculate_recovery_plan(db, FACTORY_ID)
    recs = rec_service.generate_from_plan(db, plan)

    print(f"\nRecovery plan: {len(plan.selected)} selected, "
          f"{len(plan.delayed)} delayed, {len(plan.rejected)} rejected, "
          f"{plan.used_capacity_kw:.0f}/{plan.generator_capacity_kw:.0f} kW used")
    for entry in plan.rejected:
        print(f"  rejected: {entry.machine_id} -> {entry.decision_code}")
    print(f"Recommendations: {len(recs)} active")

    events = list(db.execute(
        select(models.PowerEvent).order_by(models.PowerEvent.started_at)).scalars())
    print(f"Power events: {len(events)}")
    for ev in events:
        print(f"  {ev.event_type} severity={ev.severity} "
              f"duration={ev.duration_s if ev.duration_s is not None else 'ongoing'}s")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh", action="store_true",
                        help="clear telemetry, power events, plans and "
                             "recommendations before running")
    args = parser.parse_args()

    init_db()
    with SessionLocal() as db:
        seed(db)
        run_demo(db, fresh=args.fresh)
    print("\nDemo state ready.")


if __name__ == "__main__":
    main()
