from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.utils import utcnow


class Factory(Base):
    __tablename__ = "factories"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    industry: Mapped[str] = mapped_column(String, default="")
    nominal_voltage_v: Mapped[float] = mapped_column(Float, nullable=False)
    generator_capacity_kw: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String, default="TND")

    machines: Mapped[list[Machine]] = relationship(back_populates="factory")


class Machine(Base):
    __tablename__ = "machines"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    factory_id: Mapped[str] = mapped_column(ForeignKey("factories.id"), index=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    machine_type: Mapped[str] = mapped_column(String, nullable=False)  # compressor|cold_storage|packaging|emergency
    rated_power_kw: Mapped[float] = mapped_column(Float, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, nullable=False)
    essential: Mapped[bool] = mapped_column(Boolean, default=False)
    depends_on_id: Mapped[str | None] = mapped_column(ForeignKey("machines.id"), nullable=True)
    fallback_depends_on_id: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, default="RUNNING")  # RUNNING|STOPPED|OFFLINE
    maintenance_state: Mapped[str] = mapped_column(String, default="NONE")  # NONE|INSPECTION_PENDING|UNDER_MAINTENANCE

    factory: Mapped[Factory] = relationship(back_populates="machines")
    components: Mapped[list[Component]] = relationship(back_populates="machine")


class Component(Base):
    __tablename__ = "components"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    machine_id: Mapped[str] = mapped_column(ForeignKey("machines.id"), index=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    component_type: Mapped[str] = mapped_column(String, nullable=False)  # MOTOR|BEARING|COOLING_CIRCUIT|PRESSURE_CIRCUIT

    machine: Mapped[Machine] = relationship(back_populates="components")


class TelemetryReading(Base):
    __tablename__ = "telemetry_readings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    machine_id: Mapped[str] = mapped_column(ForeignKey("machines.id"), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    source: Mapped[str] = mapped_column(String, default="MOCK")  # MOCK|WOKWI|REAL
    scenario: Mapped[str | None] = mapped_column(String, nullable=True)
    voltage_v: Mapped[float] = mapped_column(Float, nullable=False)
    current_a: Mapped[float] = mapped_column(Float, nullable=False)
    motor_temperature_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    bearing_vibration_mm_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    cooling_pressure_bar: Mapped[float | None] = mapped_column(Float, nullable=True)


class PowerEvent(Base):
    __tablename__ = "power_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    factory_id: Mapped[str] = mapped_column(ForeignKey("factories.id"), index=True)
    event_type: Mapped[str] = mapped_column(String, nullable=False)  # VOLTAGE_SAG|BROWNOUT|OUTAGE|POWER_RESTORED|GENERATOR_MODE
    severity: Mapped[str] = mapped_column(String, nullable=False)  # LOW|MEDIUM|HIGH|CRITICAL
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    duration_s: Mapped[float | None] = mapped_column(Float, nullable=True)
    min_voltage_v: Mapped[float | None] = mapped_column(Float, nullable=True)
    affected_machine_ids: Mapped[list] = mapped_column(JSON, default=list)


class PowerAsset(Base):
    """First-class power source: the grid or the backup generator.

    Grid rows leave the generator-specific columns NULL and vice versa; the
    schemas expose only meaningful fields per asset type.
    """
    __tablename__ = "power_assets"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    factory_id: Mapped[str] = mapped_column(ForeignKey("factories.id"), index=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    asset_type: Mapped[str] = mapped_column(String, nullable=False)  # GRID | GENERATOR
    status: Mapped[str] = mapped_column(String, nullable=False)
    # grid: AVAILABLE|DEGRADED|UNAVAILABLE — generator: OFF|STANDBY|STARTING|
    # STABILIZING|RUNNING|OVERLOADED|FAULT|MAINTENANCE|UNAVAILABLE
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    voltage_v: Mapped[float | None] = mapped_column(Float, nullable=True)
    frequency_hz: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_event: Mapped[str | None] = mapped_column(String, nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # generator-only
    rated_power_kw: Mapped[float | None] = mapped_column(Float, nullable=True)
    current_load_kw: Mapped[float | None] = mapped_column(Float, nullable=True)
    fuel_level_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    coolant_temperature_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    oil_pressure_bar: Mapped[float | None] = mapped_column(Float, nullable=True)
    battery_voltage_v: Mapped[float | None] = mapped_column(Float, nullable=True)
    runtime_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    health_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    maintenance_state: Mapped[str] = mapped_column(String, default="NONE")
    last_started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # state-machine bookkeeping (simulated seconds in current state)
    state_elapsed_s: Mapped[float] = mapped_column(Float, default=0.0)
    stopping: Mapped[bool] = mapped_column(Boolean, default=False)  # cooldown flag
    last_failure_code: Mapped[str | None] = mapped_column(String, nullable=True)


class PowerAssetTelemetry(Base):
    __tablename__ = "power_asset_telemetry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[str] = mapped_column(ForeignKey("power_assets.id"), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    voltage_v: Mapped[float | None] = mapped_column(Float, nullable=True)
    frequency_hz: Mapped[float | None] = mapped_column(Float, nullable=True)
    current_load_kw: Mapped[float | None] = mapped_column(Float, nullable=True)
    fuel_level_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    coolant_temperature_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    oil_pressure_bar: Mapped[float | None] = mapped_column(Float, nullable=True)
    battery_voltage_v: Mapped[float | None] = mapped_column(Float, nullable=True)
    runtime_hours: Mapped[float | None] = mapped_column(Float, nullable=True)


class PowerSourceStatus(Base):
    """Per-factory active power source (GRID|NONE|TRANSFER_TO_GENERATOR|
    GENERATOR|TRANSFER_TO_GRID) with transition bookkeeping."""
    __tablename__ = "power_source_status"

    factory_id: Mapped[str] = mapped_column(ForeignKey("factories.id"), primary_key=True)
    active_source: Mapped[str] = mapped_column(String, default="GRID")
    last_transition_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    state_elapsed_s: Mapped[float] = mapped_column(Float, default=0.0)
    grid_stable_elapsed_s: Mapped[float] = mapped_column(Float, default=0.0)


class Recommendation(Base):
    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    factory_id: Mapped[str] = mapped_column(ForeignKey("factories.id"), index=True)
    machine_id: Mapped[str | None] = mapped_column(ForeignKey("machines.id"), nullable=True)
    decision_code: Mapped[str] = mapped_column(String, nullable=False)
    severity: Mapped[str] = mapped_column(String, nullable=False)
    reason_codes: Mapped[list] = mapped_column(JSON, default=list)
    consequence_code: Mapped[str | None] = mapped_column(String, nullable=True)
    action_code: Mapped[str] = mapped_column(String, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=5)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # PROPOSED | ACKNOWLEDGED | APPLIED_EXTERNALLY | REJECTED — PowerShield
    # proposes; humans apply actions externally.
    status: Mapped[str] = mapped_column(String, default="PROPOSED")
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class RecoveryPlan(Base):
    __tablename__ = "recovery_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    factory_id: Mapped[str] = mapped_column(ForeignKey("factories.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    plan_json: Mapped[str] = mapped_column(Text, nullable=False)


class Incident(Base):
    """AI incident record: automated root-cause analysis / forecast plus the
    autonomous (simulated) actions the engine took."""
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    factory_id: Mapped[str] = mapped_column(ForeignKey("factories.id"), index=True)
    incident_type: Mapped[str] = mapped_column(String, index=True)
    machine_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    severity: Mapped[str] = mapped_column(String, default="WARNING")   # INFO|WARNING|CRITICAL
    status: Mapped[str] = mapped_column(String, default="OPEN")        # OPEN|RESOLVED
    title: Mapped[str] = mapped_column(String, default="")
    root_cause_code: Mapped[str | None] = mapped_column(String, nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    prediction: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    actions: Mapped[list] = mapped_column(JSON, default=list)
    prevention: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class Report(Base):
    """A generated incident PDF report and its email delivery status."""
    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    factory_id: Mapped[str] = mapped_column(String, index=True)
    incident_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    title: Mapped[str] = mapped_column(String, default="")
    filename: Mapped[str] = mapped_column(String, default="")
    path: Mapped[str] = mapped_column(String, default="")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    emailed_to: Mapped[str | None] = mapped_column(String, nullable=True)
    emailed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    email_status: Mapped[str] = mapped_column(String, default="NOT_SENT")  # NOT_SENT|SENT|FAILED
    email_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
