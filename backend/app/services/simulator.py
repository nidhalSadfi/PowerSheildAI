"""Phase 2 — deterministic internal telemetry simulator (no Wokwi required).

A singleton drives all factory machines plus the two power assets (grid,
backup generator). `tick()` is synchronous so tests can step scenarios
without waiting for wall-clock time; the API runs it inside an asyncio
background loop every tick_interval / speed seconds.

Bearing degradation is stateful: it grows during degradation scenarios and
persists through power scenarios (a damaged bearing does not heal), until
reset. Generator telemetry uses its own RNG stream so machine telemetry
stays byte-identical to earlier versions for the same seed.

Decision support only: the simulator portrays the *physical world* (which
machines a real operator would have running). PowerShield's analysis never
flips a machine to RUNNING by itself.
"""
from __future__ import annotations

import asyncio
import contextlib
from datetime import timedelta

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Machine, PowerAsset
from app.schemas import ScenarioName, TelemetryIn, TelemetrySource
from app.services import generator as gen_service
from app.services import ingestion, power_source
from app.services.generator import GeneratorConditions
from app.utils import utcnow

# Scenarios in which the utility grid is down
GRID_DOWN_SCENARIOS = {
    ScenarioName.OUTAGE,
    ScenarioName.GENERATOR_MODE,
    ScenarioName.GENERATOR_START_FAILURE,
    ScenarioName.GENERATOR_LOW_FUEL,
    ScenarioName.GENERATOR_OVERLOAD,
    ScenarioName.GENERATOR_UNSTABLE_OUTPUT,
    ScenarioName.GENERATOR_OVERHEATING,
    ScenarioName.GENERATOR_UNAVAILABLE,
}

# Baseline current draw per machine (A) — roughly consistent with rated power
# at 400 V three-phase; exact electrical fidelity is not the goal.
BASE_CURRENT = {
    "emergency-systems": 36.0,
    "compressor-a": 41.0,
    "compressor-b": 41.0,
    "cold-storage-a": 63.0,
    "cold-storage-b": 63.0,
    "packaging-line": 85.0,
}


class Simulator:
    def __init__(self) -> None:
        cfg = get_settings().simulator
        self.seed = cfg.random_seed
        self.tick_interval_s = cfg.tick_interval_s
        self._task: asyncio.Task | None = None
        self._reset_state()

    def _reset_state(self) -> None:
        self.running = False
        self.scenario = ScenarioName.NORMAL
        self.speed = 1.0
        self.tick_count = 0
        self.scenario_tick_count = 0
        self.degradation_level = 0.0
        self.degradation_target = "compressor-b"
        self.locked_out: set[str] = set()
        self.generator_powered: set[str] = set()  # machines the AI keeps on generator
        self._ups_online = False
        self.sim_time = None  # advances by tick_interval_s per tick (stable slopes)
        self.rng = np.random.default_rng(self.seed)
        self.gen_rng = np.random.default_rng(self.seed + 1)  # separate stream
        self._scenario_entered = True
        self._analyzed_transition = None

    # ------------------------------------------------------------- controls

    def start(self, scenario: ScenarioName | None = None, speed: float | None = None) -> None:
        if scenario is not None:
            self.set_scenario(scenario)
        if speed is not None:
            self.speed = speed
        self.running = True

    def pause(self) -> None:
        self.running = False

    def reset(self, db: Session) -> None:
        self._reset_state()
        self._apply_machine_status(db)
        self._reset_power_assets(db)
        db.commit()

    def set_scenario(self, scenario: ScenarioName) -> None:
        if scenario != self.scenario:
            self.scenario = scenario
            self.scenario_tick_count = 0
            self._scenario_entered = False

    def set_speed(self, speed: float) -> None:
        self.speed = speed

    def set_target(self, machine_id: str) -> None:
        """Choose which compressor the degradation scenarios act on."""
        if machine_id != self.degradation_target:
            self.degradation_target = machine_id
            self.degradation_level = 0.0

    # ------------------------------------------------------------- status

    def status(self) -> dict:
        return {
            "running": self.running,
            "scenario": self.scenario,
            "speed": self.speed,
            "tick_count": self.tick_count,
            "scenario_tick_count": self.scenario_tick_count,
            "degradation_level": round(self.degradation_level, 4),
            "degradation_target": self.degradation_target,
            "locked_out": sorted(self.locked_out),
            "generator_powered": sorted(self.generator_powered),
            "tick_interval_s": self.tick_interval_s,
            "seed": self.seed,
        }

    # ------------------------------------------------------------- tick

    def tick(self, db: Session) -> None:
        self.tick_count += 1
        self.scenario_tick_count += 1
        if self.sim_time is None:
            self.sim_time = utcnow()
        else:
            self.sim_time += timedelta(seconds=self.tick_interval_s)
        self._advance_degradation()

        gen = gen_service.get_generator(db)
        if not self._scenario_entered:
            self._on_scenario_enter(db, gen)
            self._scenario_entered = True

        grid_ok = self.scenario not in GRID_DOWN_SCENARIOS
        self._update_grid_asset(db, grid_ok)
        self._update_generator(db, gen, grid_ok)
        row = power_source.advance(db, "factory-1", grid_ok, gen,
                                   self.tick_interval_s, self.sim_time)
        if get_settings().ups_enabled:
            from app.services import ups as ups_service
            self._ups_online = ups_service.advance(
                db, ups_service.get_ups(db), grid_ok, gen_service.is_supplying(gen),
                self.locked_out, self.tick_interval_s, self.sim_time)
        else:
            self._ups_online = False

        machines = list(db.execute(select(Machine)).scalars())
        self._apply_machine_status(db, machines, gen)
        for machine in machines:
            payload = self._generate_reading(machine, gen, row.active_source)
            ingestion.process_telemetry(db, payload, commit=False)

        self._maybe_auto_analyze(db, row, gen, grid_ok)
        try:
            from app.services import incidents
            incidents.evaluate(db, "factory-1", self, grid_ok, gen)
        except Exception:
            pass  # incident analysis must never break the simulation loop
        db.commit()

    # ------------------------------------------------------------- scenario hooks

    def _on_scenario_enter(self, db: Session, gen: PowerAsset | None) -> None:
        if gen is None:
            return
        if self.scenario == ScenarioName.GENERATOR_LOW_FUEL:
            gen.fuel_level_percent = 16.0
        elif self.scenario == ScenarioName.GENERATOR_MODE:
            # Legacy scenario: the operator has already brought the generator up.
            gen.available = True
            gen.stopping = False
            gen.maintenance_state = "NONE"
            gen.status = "RUNNING"
            gen.state_elapsed_s = 0.0
            cfg = get_settings().generator
            gen.voltage_v = cfg.nominal_voltage_v
            gen.frequency_hz = cfg.nominal_frequency_hz
            gen.last_started_at = self.sim_time.replace(tzinfo=None)

    def _conditions(self, gen: PowerAsset | None = None) -> GeneratorConditions:
        s = self.scenario
        forced_load = None
        if s == ScenarioName.GENERATOR_OVERLOAD and gen is not None:
            forced_load = 1.15 * (gen.rated_power_kw or 180.0)
        return GeneratorConditions(
            start_failure=s == ScenarioName.GENERATOR_START_FAILURE,
            forced_load_kw=forced_load,
            unstable_output=s == ScenarioName.GENERATOR_UNSTABLE_OUTPUT,
            overheating=s == ScenarioName.GENERATOR_OVERHEATING,
            unavailable=s == ScenarioName.GENERATOR_UNAVAILABLE,
            fuel_drain_multiplier=25.0 if s == ScenarioName.GENERATOR_LOW_FUEL else 1.0,
        )

    # ------------------------------------------------------------- power assets

    def _update_grid_asset(self, db: Session, grid_ok: bool) -> None:
        grid = power_source.get_grid(db)
        if grid is None:
            return
        n = self.gen_rng.normal
        if not grid_ok:
            grid.available = False
            grid.status = "UNAVAILABLE"
            grid.voltage_v = round(float(np.clip(abs(n(0.5, 0.5)), 0, 3)), 1)
            grid.frequency_hz = 0.0
        elif self.scenario == ScenarioName.UNDERVOLTAGE:
            grid.available = True
            grid.status = "DEGRADED"
            grid.voltage_v = round(float(np.clip(n(315, 8), 290, 338)), 1)
            grid.frequency_hz = round(float(n(49.6, 0.1)), 2)
        else:
            grid.available = True
            grid.status = "AVAILABLE"
            grid.voltage_v = round(float(np.clip(n(400, 3), 390, 410)), 1)
            grid.frequency_hz = round(float(n(50.0, 0.03)), 2)
        grid.last_seen_at = self.sim_time.replace(tzinfo=None)

    def _generator_load_kw(self, db: Session, gen: PowerAsset) -> float:
        """Load the generator actually carries: only while it feeds the bus.
        After transfer back to the grid, machine load belongs to the grid."""
        if not gen_service.is_supplying(gen):
            return 0.0
        row = power_source.get_status_row(db)
        if row.active_source not in ("GENERATOR", "TRANSFER_TO_GENERATOR"):
            return 0.0
        running = db.execute(select(Machine).where(Machine.status == "RUNNING")).scalars()
        return float(sum(m.rated_power_kw for m in running))

    def _update_generator(self, db: Session, gen: PowerAsset | None, grid_ok: bool) -> None:
        if gen is None:
            return
        conditions = self._conditions(gen)
        # Simulated auto-start on outage (portrays the site's ATS behaviour;
        # PowerShield itself only analyzes).
        if (not grid_ok and gen.status in gen_service.STARTABLE_STATES
                and not conditions.unavailable
                and get_settings().auto_recovery_analysis):
            gen_service.request_start(gen, self.sim_time)
        if grid_ok and self.scenario == ScenarioName.GENERATOR_NORMAL \
                and gen.status == "OFF":
            gen.status = "STANDBY"

        load = self._generator_load_kw(db, gen)
        gen_service.advance(db, gen, self.tick_interval_s, load, conditions,
                            self.gen_rng, self.sim_time)
        grid = power_source.get_grid(db)
        if grid is not None:
            grid.last_event = None if grid.available else "OUTAGE"

    def _maybe_auto_analyze(self, db: Session, row, gen: PowerAsset | None,
                            grid_ok: bool) -> None:
        """Run recovery analysis once per source transition when it matters."""
        if not get_settings().auto_recovery_analysis:
            return
        marker = (row.active_source, row.last_transition_at)
        if marker == self._analyzed_transition:
            return
        needs_analysis = (
            row.active_source == "GENERATOR"
            or (row.active_source == "NONE" and not grid_ok
                and (gen is None or not gen_service.can_start(gen)[0]
                     or gen.status in ("FAULT", "UNAVAILABLE")))
        )
        if needs_analysis:
            from app.services import auto_recovery
            auto_recovery.run_analysis(db, "factory-1")
            self._analyzed_transition = marker
            if get_settings().autonomous_actions:
                from app.services.allocation import latest_plan
                plan = latest_plan(db, "factory-1")
                self.generator_powered = (
                    {e["machine_id"] for e in plan.get("selected", [])}
                    if plan else set())

    def _reset_power_assets(self, db: Session) -> None:
        gen = gen_service.get_generator(db)
        if gen is not None:
            gen.status = "STANDBY"
            gen.available = True
            gen.stopping = False
            gen.state_elapsed_s = 0.0
            gen.current_load_kw = 0.0
            gen.fuel_level_percent = 85.0
            gen.coolant_temperature_c = 24.0
            gen.oil_pressure_bar = 0.0
            gen.battery_voltage_v = 25.6
            gen.health_score = 100.0
            gen.maintenance_state = "NONE"
            gen.voltage_v = 0.0
            gen.frequency_hz = 0.0
            gen.last_failure_code = None
        ups = db.get(PowerAsset, get_settings().ups.asset_id)
        if ups is not None:
            ups.status = "STANDBY"
            ups.available = True
            ups.voltage_v = 0.0
            ups.current_load_kw = 0.0
            ups.fuel_level_percent = get_settings().ups.initial_soc_pct
        self._ups_online = False
        grid = power_source.get_grid(db)
        if grid is not None:
            grid.available = True
            grid.status = "AVAILABLE"
            grid.voltage_v = 400.0
            grid.frequency_hz = 50.0
            grid.last_event = None
        row = power_source.get_status_row(db)
        row.active_source = "GRID"
        row.state_elapsed_s = 0.0
        row.grid_stable_elapsed_s = 0.0
        row.last_transition_at = None
        self._analyzed_transition = None

    # ------------------------------------------------------------- machines

    def _advance_degradation(self) -> None:
        cfg = get_settings().simulator
        if self.scenario == ScenarioName.EARLY_BEARING_DEGRADATION:
            target, step = cfg.early_degradation_target, cfg.early_degradation_step
        elif self.scenario == ScenarioName.ADVANCED_BEARING_DEGRADATION:
            target, step = cfg.advanced_degradation_target, cfg.advanced_degradation_step
        else:
            return
        if self.degradation_level < target:
            self.degradation_level = min(target, self.degradation_level + step)

    def _machine_running(self, machine: Machine, gen: PowerAsset | None) -> bool:
        if machine.id in self.locked_out:
            return False  # AI isolated this machine
        if self.scenario in GRID_DOWN_SCENARIOS:
            if self._ups_online:
                return True  # UPS bridges the load until the generator takes over
            if not gen_service.is_supplying(gen):
                return False
            # Autonomous mode: the AI keeps the recovery-plan-selected machines
            # running on the generator (priority within capacity, unsafe held).
            if get_settings().autonomous_actions and self.generator_powered:
                return machine.id in self.generator_powered
            # Decision-support default: only emergency systems auto-run.
            return machine.machine_type == "emergency"
        return True

    def _apply_machine_status(self, db: Session, machines: list[Machine] | None = None,
                              gen: PowerAsset | None = None) -> None:
        machines = machines or list(db.execute(select(Machine)).scalars())
        powered = (self.scenario not in GRID_DOWN_SCENARIOS
                   or gen_service.is_supplying(gen) or self._ups_online)
        for m in machines:
            if self._machine_running(m, gen):
                m.status = "RUNNING"
            elif powered:
                m.status = "STOPPED"
            else:
                m.status = "OFFLINE"

    def _bus_voltage(self, gen: PowerAsset | None) -> float:
        n = self.rng.normal
        if self.scenario in GRID_DOWN_SCENARIOS:
            if gen_service.is_supplying(gen):
                return float(np.clip(n(gen.voltage_v or 396, 1.5), 0, 460))
            if self._ups_online:
                return float(np.clip(n(get_settings().ups.nominal_voltage_v - 2, 1.0), 0, 460))
            return float(np.clip(abs(n(0.5, 0.5)), 0.0, 3.0))
        if self.scenario == ScenarioName.UNDERVOLTAGE:
            return float(np.clip(n(315, 8), 290, 338))
        return float(np.clip(n(400, 3), 390, 410))

    def _generate_reading(self, machine: Machine, gen: PowerAsset | None,
                          active_source: str) -> TelemetryIn:
        n = self.rng.normal
        voltage = self._bus_voltage(gen)
        running = self._machine_running(machine, gen)
        base_current = BASE_CURRENT.get(machine.id, 40.0)

        if not running:
            current = float(abs(n(0.1, 0.05)))
        else:
            current = base_current * float(n(1.0, 0.02))
            if self.scenario == ScenarioName.UNDERVOLTAGE:
                current *= 1.14  # constant-power load draws more at low voltage

        temp = vib = pres = None
        if machine.machine_type == "compressor":
            d = self.degradation_level if machine.id == self.degradation_target else 0.0
            if running:
                temp = 54 + d * 38 + float(n(0, 1.2))
                vib = max(0.0, 2.15 + d * 6.5 + float(n(0, 0.12 + d * 0.25)))
                pres = float(np.clip(n(8.0, 0.07), 7.6, 8.4))
                if machine.id == self.degradation_target:
                    current *= 1.0 + d * 0.12
            else:
                temp = 35 + float(abs(n(3, 2)))
                vib = float(abs(n(0.05, 0.03)))
                pres = float(np.clip(n(7.2, 0.3), 6.0, 8.2))

        generator_on = (self.scenario in GRID_DOWN_SCENARIOS
                        and gen_service.is_supplying(gen))

        return TelemetryIn(
            machine_id=machine.id,
            source=TelemetrySource.MOCK,
            timestamp=self.sim_time,
            scenario=self.scenario.value,
            generator_on=generator_on,
            voltage_v=round(voltage, 2),
            current_a=round(max(0.0, current), 2),
            motor_temperature_c=None if temp is None else round(temp, 2),
            bearing_vibration_mm_s=None if vib is None else round(vib, 3),
            cooling_pressure_bar=None if pres is None else round(pres, 3),
        )

    # ------------------------------------------------------------- async loop

    async def run_loop(self, session_factory) -> None:
        while True:
            if self.running:
                with session_factory() as db:
                    self.tick(db)
            await asyncio.sleep(self.tick_interval_s / self.speed)

    def ensure_loop(self, session_factory) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self.run_loop(session_factory))

    async def stop_loop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None


simulator = Simulator()
