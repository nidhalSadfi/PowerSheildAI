export type HealthStatus = 'HEALTHY' | 'MONITOR' | 'WARNING' | 'CRITICAL';
export type MachineStatus = 'RUNNING' | 'STOPPED' | 'OFFLINE';
export type PowerState =
  | 'NORMAL' | 'VOLTAGE_SAG' | 'BROWNOUT' | 'OUTAGE' | 'POWER_RESTORED' | 'GENERATOR_MODE';
export type RestartDecision =
  | 'SAFE_TO_RESTART' | 'RESTART_WITH_MONITORING' | 'INSPECTION_REQUIRED' | 'BLOCKED';
export type Scenario =
  | 'NORMAL' | 'EARLY_BEARING_DEGRADATION' | 'ADVANCED_BEARING_DEGRADATION'
  | 'UNDERVOLTAGE' | 'OUTAGE' | 'POWER_RESTORED' | 'GENERATOR_MODE'
  | 'GENERATOR_NORMAL' | 'GENERATOR_START_FAILURE' | 'GENERATOR_LOW_FUEL'
  | 'GENERATOR_OVERLOAD' | 'GENERATOR_UNSTABLE_OUTPUT' | 'GENERATOR_OVERHEATING'
  | 'GENERATOR_UNAVAILABLE';
export type GeneratorState =
  | 'OFF' | 'STANDBY' | 'STARTING' | 'STABILIZING' | 'RUNNING'
  | 'OVERLOADED' | 'FAULT' | 'MAINTENANCE' | 'UNAVAILABLE';
export type ActiveSource =
  | 'GRID' | 'NONE' | 'TRANSFER_TO_GENERATOR' | 'GENERATOR' | 'TRANSFER_TO_GRID';
export type RecommendationStatus =
  | 'PROPOSED' | 'ACKNOWLEDGED' | 'APPLIED_EXTERNALLY' | 'REJECTED';
export type Severity = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';

export interface Factory {
  id: string;
  name: string;
  industry: string;
  nominal_voltage_v: number;
  generator_capacity_kw: number;
  currency: string;
}

export interface Machine {
  id: string;
  factory_id: string;
  name: string;
  machine_type: string;
  rated_power_kw: number;
  priority: number;
  essential: boolean;
  depends_on_id: string | null;
  fallback_depends_on_id: string | null;
  status: MachineStatus;
  maintenance_state: string;
}

export interface Component {
  id: string;
  machine_id: string;
  name: string;
  component_type: string;
}

export interface Telemetry {
  id: number;
  machine_id: string;
  timestamp: string;
  source: string;
  scenario: string | null;
  voltage_v: number;
  current_a: number;
  motor_temperature_c: number | null;
  bearing_vibration_mm_s: number | null;
  cooling_pressure_bar: number | null;
}

export interface RuleResult {
  rule_code: string;
  severity: Severity;
  values: Record<string, number | null>;
  timestamp: string;
  explanation_code: string;
}

export interface Trends {
  machine_id: string;
  window_size: number;
  sample_count: number;
  moving_averages: Record<string, number | null>;
  vibration_slope_per_s: number | null;
  temperature_slope_per_s: number | null;
  consecutive_anomaly_count: number;
  sustained_degradation: boolean;
  timestamp: string;
}

export interface Anomaly {
  machine_id: string;
  model_available: boolean;
  status: 'OK' | 'MODEL_UNAVAILABLE' | 'NO_TELEMETRY';
  is_anomaly: boolean | null;
  anomaly_score: number | null;
  model_version: string | null;
  timestamp: string | null;
}

export interface HealthPenalty {
  code: string;
  points: number;
}

export interface ComponentHealth {
  component_id: string;
  name: string;
  component_type: string;
  score: number;
  status: HealthStatus;
  penalties: HealthPenalty[];
  reason_codes: string[];
}

export interface MachineHealth {
  machine_id: string;
  score: number;
  status: HealthStatus;
  penalties: HealthPenalty[];
  limiting_component: string | null;
  reason_codes: string[];
  components: ComponentHealth[];
  timestamp: string;
}

export interface PowerEvent {
  id: number;
  factory_id: string;
  event_type: PowerState;
  severity: Severity;
  started_at: string;
  ended_at: string | null;
  duration_s: number | null;
  min_voltage_v: number | null;
  affected_machine_ids: string[];
}

export interface PowerStatus {
  factory_id: string;
  state: PowerState;
  active_event: PowerEvent | null;
  bus_voltage_v: number | null;
  timestamp: string;
}

export interface PowerAsset {
  id: string;
  factory_id: string;
  name: string;
  asset_type: 'GRID' | 'GENERATOR';
  status: string;
  available: boolean;
  voltage_v: number | null;
  frequency_hz: number | null;
  last_event: string | null;
  last_seen_at: string | null;
  rated_power_kw: number | null;
  current_load_kw: number | null;
  remaining_capacity_kw: number | null;
  fuel_level_percent: number | null;
  coolant_temperature_c: number | null;
  oil_pressure_bar: number | null;
  battery_voltage_v: number | null;
  runtime_hours: number | null;
  health_score: number | null;
  maintenance_state: string;
  last_started_at: string | null;
  state_elapsed_s: number;
  state_duration_s: number | null;
  stopping: boolean;
  last_failure_code: string | null;
}

export interface PowerAssetTelemetry {
  id: number;
  asset_id: string;
  timestamp: string;
  voltage_v: number | null;
  frequency_hz: number | null;
  current_load_kw: number | null;
  fuel_level_percent: number | null;
  coolant_temperature_c: number | null;
  oil_pressure_bar: number | null;
  battery_voltage_v: number | null;
  runtime_hours: number | null;
}

export interface PowerSource {
  factory_id: string;
  active_source: ActiveSource;
  in_transfer: boolean;
  grid_available: boolean;
  generator_available: boolean;
  generator_state: GeneratorState;
  bus_voltage_v: number | null;
  bus_frequency_hz: number | null;
  last_transition_at: string | null;
  timestamp: string;
}

export interface GeneratorHealth {
  asset_id: string;
  score: number;
  status: HealthStatus;
  penalties: HealthPenalty[];
  reason_codes: string[];
  rules: RuleResult[];
  timestamp: string;
}

export interface RestartRisk {
  machine_id: string;
  risk_score: number;
  decision_code: RestartDecision;
  reason_codes: string[];
  required_action_code: string;
  inputs: Record<string, unknown>;
  timestamp: string;
}

export interface AllocationEntry {
  machine_id: string;
  machine_name: string;
  rated_power_kw: number;
  priority: number;
  decision_code: string;
  reason_codes: string[];
  start_order: number | null;
  dependency_warnings: string[];
}

export interface RecoveryPlan {
  factory_id: string;
  status: 'OK' | 'NO_BACKUP_POWER_AVAILABLE';
  emergency_action_codes: string[];
  generator_capacity_kw: number;
  used_capacity_kw: number;
  remaining_capacity_kw: number;
  selected: AllocationEntry[];
  delayed: AllocationEntry[];
  rejected: AllocationEntry[];
  dependency_warnings: string[];
  reason_codes: string[];
  timestamp: string;
}

export interface Recommendation {
  id: number;
  factory_id: string;
  machine_id: string | null;
  decision_code: string;
  severity: Severity;
  reason_codes: string[];
  consequence_code: string | null;
  action_code: string;
  priority: number;
  created_at: string;
  status: RecommendationStatus;
  acknowledged: boolean;
  acknowledged_at: string | null;
}

export interface FinancialImpact {
  factory_id: string;
  currency: string;
  is_simulated_estimate: boolean;
  loss_without_powershield: number;
  loss_with_powershield: number;
  estimated_avoided_loss: number;
  breakdown_without: Record<string, number>;
  breakdown_with: Record<string, number>;
  assumption_codes: string[];
  timestamp: string;
}

export interface SimulationStatus {
  running: boolean;
  scenario: Scenario;
  speed: number;
  tick_count: number;
  scenario_tick_count: number;
  degradation_level: number;
  tick_interval_s: number;
  seed: number;
}

export interface ApiHealth {
  status: string;
  app: string;
  model_available: boolean;
  model_version: string | null;
  timestamp: string;
}

export interface IncidentAction {
  code: string;
  machine_id?: string;
  detail?: string;
}

export interface IncidentPrediction {
  where?: string;
  why?: string[];
  eta_human?: string;
  recommended_action?: string;
  priority?: string;
  estimated_cost_if_run_to_failure_tnd?: number;
  estimated_cost_if_inspected_now_tnd?: number;
  [key: string]: unknown;
}

export type IncidentSeverity = 'INFO' | 'WARNING' | 'CRITICAL';

export interface Incident {
  id: number;
  factory_id: string;
  incident_type: string;
  machine_id: string | null;
  severity: IncidentSeverity;
  status: string;
  title: string;
  root_cause_code: string | null;
  summary: string;
  evidence: Record<string, unknown>;
  prediction: IncidentPrediction | null;
  actions: IncidentAction[];
  prevention: string[];
  created_at: string;
}

export type EmailStatus = 'NOT_SENT' | 'SENT' | 'FAILED';

export interface Report {
  id: number;
  factory_id: string;
  incident_id: number | null;
  title: string;
  filename: string;
  size_bytes: number;
  created_at: string;
  emailed_to: string | null;
  emailed_at: string | null;
  email_status: EmailStatus;
  email_detail: string | null;
  download_url: string;
}

export interface EmailResult {
  ok: boolean;
  detail: string;
}

export interface GenerateReportResponse {
  report: Report;
  email: EmailResult | null;
}
