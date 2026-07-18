from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.utils import as_utc


class UTCModel(BaseModel):
    """Base schema that coerces naive datetimes (SQLite) to UTC-aware."""

    model_config = ConfigDict(from_attributes=True)

    @field_validator("*", mode="after")
    @classmethod
    def _coerce_utc(cls, v: Any) -> Any:
        if isinstance(v, datetime):
            return as_utc(v)
        return v


# ---------------------------------------------------------------- enums

class TelemetrySource(str, Enum):
    MOCK = "MOCK"
    WOKWI = "WOKWI"
    REAL = "REAL"


class ScenarioName(str, Enum):
    NORMAL = "NORMAL"
    EARLY_BEARING_DEGRADATION = "EARLY_BEARING_DEGRADATION"
    ADVANCED_BEARING_DEGRADATION = "ADVANCED_BEARING_DEGRADATION"
    UNDERVOLTAGE = "UNDERVOLTAGE"
    OUTAGE = "OUTAGE"
    POWER_RESTORED = "POWER_RESTORED"
    GENERATOR_MODE = "GENERATOR_MODE"
    GENERATOR_NORMAL = "GENERATOR_NORMAL"
    GENERATOR_START_FAILURE = "GENERATOR_START_FAILURE"
    GENERATOR_LOW_FUEL = "GENERATOR_LOW_FUEL"
    GENERATOR_OVERLOAD = "GENERATOR_OVERLOAD"
    GENERATOR_UNSTABLE_OUTPUT = "GENERATOR_UNSTABLE_OUTPUT"
    GENERATOR_OVERHEATING = "GENERATOR_OVERHEATING"
    GENERATOR_UNAVAILABLE = "GENERATOR_UNAVAILABLE"


# ---------------------------------------------------------------- core entities

class FactoryOut(UTCModel):
    id: str
    name: str
    industry: str
    nominal_voltage_v: float
    generator_capacity_kw: float
    currency: str


class ComponentOut(UTCModel):
    id: str
    machine_id: str
    name: str
    component_type: str


class MachineOut(UTCModel):
    id: str
    factory_id: str
    name: str
    machine_type: str
    rated_power_kw: float
    priority: int
    essential: bool
    depends_on_id: str | None
    fallback_depends_on_id: str | None
    status: str
    maintenance_state: str


# ---------------------------------------------------------------- telemetry

class TelemetryIn(BaseModel):
    machine_id: str
    source: TelemetrySource = TelemetrySource.MOCK
    timestamp: datetime | None = None
    scenario: str | None = None
    generator_on: bool = False
    voltage_v: float = Field(ge=0, le=1000)
    current_a: float = Field(ge=0, le=2000)
    motor_temperature_c: float | None = Field(default=None, ge=-50, le=250)
    bearing_vibration_mm_s: float | None = Field(default=None, ge=0, le=100)
    cooling_pressure_bar: float | None = Field(default=None, ge=0, le=50)


class TelemetryOut(UTCModel):
    id: int
    machine_id: str
    timestamp: datetime
    source: str
    scenario: str | None
    voltage_v: float
    current_a: float
    motor_temperature_c: float | None
    bearing_vibration_mm_s: float | None
    cooling_pressure_bar: float | None


# ---------------------------------------------------------------- rules / trends / anomaly

class RuleResultOut(BaseModel):
    rule_code: str
    severity: str
    values: dict[str, float | None]
    timestamp: datetime
    explanation_code: str


class TrendsOut(BaseModel):
    machine_id: str
    window_size: int
    sample_count: int
    moving_averages: dict[str, float | None]
    vibration_slope_per_s: float | None
    temperature_slope_per_s: float | None
    consecutive_anomaly_count: int
    sustained_degradation: bool
    timestamp: datetime


class AnomalyOut(BaseModel):
    machine_id: str
    model_available: bool
    status: str  # OK | MODEL_UNAVAILABLE | NO_TELEMETRY
    is_anomaly: bool | None = None
    anomaly_score: float | None = None  # normalized 0..1
    model_version: str | None = None
    timestamp: datetime | None = None


# ---------------------------------------------------------------- health

class HealthPenalty(BaseModel):
    code: str
    points: float


class ComponentHealthOut(BaseModel):
    component_id: str
    name: str
    component_type: str
    score: float
    status: str
    penalties: list[HealthPenalty]
    reason_codes: list[str]


class MachineHealthOut(BaseModel):
    machine_id: str
    score: float
    status: str
    penalties: list[HealthPenalty]
    limiting_component: str | None
    reason_codes: list[str]
    components: list[ComponentHealthOut]
    timestamp: datetime


# ---------------------------------------------------------------- power

class PowerEventOut(UTCModel):
    id: int
    factory_id: str
    event_type: str
    severity: str
    started_at: datetime
    ended_at: datetime | None
    duration_s: float | None
    min_voltage_v: float | None
    affected_machine_ids: list[str]


class PowerStatusOut(BaseModel):
    factory_id: str
    state: str  # NORMAL|VOLTAGE_SAG|BROWNOUT|OUTAGE|POWER_RESTORED|GENERATOR_MODE
    active_event: PowerEventOut | None
    bus_voltage_v: float | None
    timestamp: datetime


# ---------------------------------------------------------------- power assets

class PowerAssetOut(UTCModel):
    id: str
    factory_id: str
    name: str
    asset_type: str  # GRID | GENERATOR
    status: str
    available: bool
    voltage_v: float | None
    frequency_hz: float | None
    last_event: str | None
    last_seen_at: datetime | None
    rated_power_kw: float | None
    current_load_kw: float | None
    remaining_capacity_kw: float | None = None
    fuel_level_percent: float | None
    coolant_temperature_c: float | None
    oil_pressure_bar: float | None
    battery_voltage_v: float | None
    runtime_hours: float | None
    health_score: float | None
    maintenance_state: str
    last_started_at: datetime | None
    state_elapsed_s: float
    state_duration_s: float | None = None  # expected duration of timed states
    stopping: bool
    last_failure_code: str | None


class PowerAssetTelemetryOut(UTCModel):
    id: int
    asset_id: str
    timestamp: datetime
    voltage_v: float | None
    frequency_hz: float | None
    current_load_kw: float | None
    fuel_level_percent: float | None
    coolant_temperature_c: float | None
    oil_pressure_bar: float | None
    battery_voltage_v: float | None
    runtime_hours: float | None


class PowerSourceOut(BaseModel):
    factory_id: str
    active_source: str  # GRID|NONE|TRANSFER_TO_GENERATOR|GENERATOR|TRANSFER_TO_GRID
    in_transfer: bool
    grid_available: bool
    generator_available: bool
    generator_state: str
    bus_voltage_v: float | None
    bus_frequency_hz: float | None
    last_transition_at: datetime | None
    timestamp: datetime


class GeneratorHealthOut(BaseModel):
    asset_id: str
    score: float
    status: str  # HEALTHY|MONITOR|WARNING|CRITICAL
    penalties: list[HealthPenalty]
    reason_codes: list[str]
    rules: list[RuleResultOut]
    timestamp: datetime


# ---------------------------------------------------------------- restart risk

class RestartRiskOut(BaseModel):
    machine_id: str
    risk_score: float
    decision_code: str  # SAFE_TO_RESTART|RESTART_WITH_MONITORING|INSPECTION_REQUIRED|BLOCKED
    reason_codes: list[str]
    required_action_code: str
    inputs: dict[str, Any]
    timestamp: datetime


# ---------------------------------------------------------------- recovery / allocation

class AllocationEntry(BaseModel):
    machine_id: str
    machine_name: str
    rated_power_kw: float
    priority: int
    decision_code: str
    reason_codes: list[str]
    start_order: int | None = None
    dependency_warnings: list[str] = []


class RecoveryPlanOut(BaseModel):
    factory_id: str
    status: str = "OK"  # OK | NO_BACKUP_POWER_AVAILABLE
    generator_capacity_kw: float
    used_capacity_kw: float
    remaining_capacity_kw: float
    selected: list[AllocationEntry]
    delayed: list[AllocationEntry]
    rejected: list[AllocationEntry]
    dependency_warnings: list[str]
    reason_codes: list[str]
    emergency_action_codes: list[str] = []
    timestamp: datetime


class RecommendationOut(UTCModel):
    id: int
    factory_id: str
    machine_id: str | None
    decision_code: str
    severity: str
    reason_codes: list[str]
    consequence_code: str | None
    action_code: str
    priority: int
    created_at: datetime
    status: str  # PROPOSED|ACKNOWLEDGED|APPLIED_EXTERNALLY|REJECTED
    acknowledged: bool
    acknowledged_at: datetime | None


class RecommendationStatusIn(BaseModel):
    status: str = Field(pattern="^(PROPOSED|ACKNOWLEDGED|APPLIED_EXTERNALLY|REJECTED)$")


class FinancialImpactOut(BaseModel):
    factory_id: str
    currency: str
    is_simulated_estimate: bool = True
    loss_without_powershield: float
    loss_with_powershield: float
    estimated_avoided_loss: float
    breakdown_without: dict[str, float]
    breakdown_with: dict[str, float]
    assumption_codes: list[str]
    timestamp: datetime


# ---------------------------------------------------------------- simulation

class SimulationStatusOut(BaseModel):
    running: bool
    scenario: ScenarioName
    speed: float
    tick_count: int
    scenario_tick_count: int
    degradation_level: float
    degradation_target: str = "compressor-b"
    locked_out: list[str] = []
    generator_powered: list[str] = []
    tick_interval_s: float
    seed: int


class ScenarioChangeIn(BaseModel):
    scenario: ScenarioName


class SpeedChangeIn(BaseModel):
    speed: float = Field(gt=0, le=60)


class TargetChangeIn(BaseModel):
    machine_id: str


class SimulationStartIn(BaseModel):
    scenario: ScenarioName | None = None
    speed: float | None = Field(default=None, gt=0, le=60)
