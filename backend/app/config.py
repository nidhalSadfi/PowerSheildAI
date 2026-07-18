"""Central configuration. All tunable thresholds, costs and simulator knobs
live here so business rules are never buried in route handlers."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/


class RuleThresholds(BaseModel):
    outage_voltage_v: float = 10.0
    undervoltage_v: float = 340.0
    critical_temperature_c: float = 85.0
    critical_vibration_mm_s: float = 7.0
    low_pressure_bar: float = 6.0
    high_current_a: float = 46.0
    stress_voltage_v: float = 370.0
    # slopes are per second
    vibration_slope_warn: float = 0.004
    temperature_slope_warn: float = 0.008


class TrendConfig(BaseModel):
    window_size: int = 30              # readings used for slopes
    moving_average_window: int = 10
    min_points_for_slope: int = 8
    sustained_min_consecutive_anomalies: int = 5
    sustained_vibration_level_mm_s: float = 3.2
    running_current_threshold_a: float = 5.0  # below this a machine is considered stopped


class HealthConfig(BaseModel):
    anomaly_component_weight: float = 20.0
    anomaly_machine_weight: float = 15.0
    sustained_degradation_penalty: float = 15.0
    recent_undervoltage_penalty: float = 8.0
    recent_outage_penalty: float = 10.0
    maintenance_pending_penalty: float = 10.0
    recent_power_event_window_s: int = 900


class RestartRiskConfig(BaseModel):
    machine_health_weight: float = 0.35
    bearing_health_weight: float = 0.30
    anomaly_weight: float = 15.0
    sustained_degradation_points: float = 10.0
    recent_outage_points: float = 8.0
    recent_undervoltage_points: float = 6.0
    elevated_temperature_points: float = 5.0
    critical_temperature_points: float = 10.0
    maintenance_pending_points: float = 15.0
    safe_below: float = 20.0
    monitoring_below: float = 45.0
    inspection_below: float = 75.0
    hard_block_health_below: float = 15.0


class FinancialConfig(BaseModel):
    """All values are simulated demo estimates in TND, not real market data."""
    product_value_cold_storage_tnd: float = 80_000.0
    spoilage_fraction_without: float = 0.75
    spoilage_fraction_with: float = 0.05
    catastrophic_repair_cost_tnd: float = 45_000.0
    planned_repair_cost_tnd: float = 6_000.0
    inspection_cost_tnd: float = 800.0
    transfer_cost_tnd: float = 500.0
    downtime_cost_per_hour_tnd: float = 1_200.0
    downtime_hours_without: float = 48.0
    downtime_hours_with: float = 6.0


class GeneratorConfig(BaseModel):
    """Backup-generator simulation, thresholds and state-machine timings.

    Timings are in simulated seconds (one simulator tick = tick_interval_s),
    so tests and accelerated demos never block on wall-clock sleeps.
    """
    asset_id: str = "generator-main"
    start_delay_s: float = 12.0        # STARTING duration
    stabilize_delay_s: float = 10.0    # STABILIZING duration
    cooldown_s: float = 20.0           # unloaded run before returning to STANDBY
    nominal_voltage_v: float = 400.0
    nominal_frequency_hz: float = 50.0
    voltage_tolerance_v: float = 15.0
    frequency_tolerance_hz: float = 1.5
    fuel_warning_pct: float = 40.0
    fuel_critical_pct: float = 15.0
    min_fuel_to_start_pct: float = 10.0
    allocation_min_fuel_pct: float = 20.0
    fuel_pct_per_min_full_load: float = 1.2
    oil_pressure_min_bar: float = 2.5
    oil_pressure_nominal_bar: float = 4.2
    coolant_max_c: float = 95.0
    coolant_nominal_c: float = 78.0
    battery_min_v: float = 23.0
    battery_nominal_v: float = 25.6
    health_critical_below: float = 40.0


class UpsConfig(BaseModel):
    """Uninterruptible Power Supply — bridges the gap between grid loss and the
    generator taking over, so the load never sees an interruption."""
    asset_id: str = "ups-main"
    nominal_voltage_v: float = 400.0
    capacity_kwh: float = 5.0            # battery energy; sized to outlast a generator start
    initial_soc_pct: float = 100.0
    recharge_pct_per_min: float = 40.0   # recharge while grid or generator is present
    min_soc_to_bridge_pct: float = 2.0


class PowerSourceConfig(BaseModel):
    transfer_duration_s: float = 4.0       # TRANSFER_TO_* dwell time
    grid_stable_duration_s: float = 10.0   # sustained normal voltage before re-transfer


class SimulatorConfig(BaseModel):
    tick_interval_s: float = 2.0
    random_seed: int = 42
    early_degradation_target: float = 0.35
    advanced_degradation_target: float = 0.85
    early_degradation_step: float = 0.005
    advanced_degradation_step: float = 0.008
    history_cap_per_machine: int = 5000


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="POWERSHIELD_", extra="ignore")

    app_name: str = "PowerShield AI"
    debug: bool = False
    database_url: str = f"sqlite:///{BASE_DIR / 'powershield.db'}"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    model_dir: Path = BASE_DIR / "app" / "ai" / "artifacts"
    dataset_dir: Path = BASE_DIR / "data"
    telemetry_history_default_limit: int = 150

    # Decision support only: analysis may run automatically, equipment control
    # never does. AUTO_EQUIPMENT_CONTROL exists to make that explicit.
    auto_recovery_analysis: bool = True
    auto_equipment_control: bool = False
    # AI may autonomously act *inside the simulation* (isolate a failed machine,
    # shed load to protect the generator). Off by default to preserve the
    # decision-support invariant; enable for the demo with
    # POWERSHIELD_AUTONOMOUS_ACTIONS=true. Real equipment is never touched either way.
    autonomous_actions: bool = True

    # Email / reporting. Secrets come from backend/.env (gitignored), never code.
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    mail_from: str = ""
    mail_enabled: bool = False          # allow outbound email at all
    alert_email_enabled: bool = False   # auto-email WARNING/CRITICAL incidents
    alert_recipient: str = ""
    reports_dir: Path = BASE_DIR / "data" / "reports"

    # UPS battery bridge: carries the load during the grid-loss -> generator gap.
    # On for the demo; the base power-model tests run with it off.
    ups_enabled: bool = True

    rules: RuleThresholds = RuleThresholds()
    generator: GeneratorConfig = GeneratorConfig()
    power_source: PowerSourceConfig = PowerSourceConfig()
    ups: UpsConfig = UpsConfig()
    trends: TrendConfig = TrendConfig()
    health: HealthConfig = HealthConfig()
    restart_risk: RestartRiskConfig = RestartRiskConfig()
    financial: FinancialConfig = FinancialConfig()
    simulator: SimulatorConfig = SimulatorConfig()


@lru_cache
def get_settings() -> Settings:
    return Settings()
