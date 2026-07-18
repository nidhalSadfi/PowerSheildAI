import type {
  Anomaly, ApiHealth, Component, Factory, FinancialImpact, GeneratorHealth,
  Machine, MachineHealth, PowerAsset, PowerAssetTelemetry, PowerEvent,
  PowerSource, PowerStatus, Recommendation, RecommendationStatus, RecoveryPlan,
  RestartRisk, RuleResult, Scenario, SimulationStatus, Telemetry, Trends,
  Incident, Report, GenerateReportResponse, EmailResult,
} from './types';

const BASE = '/api';

export class ApiError extends Error {
  code: string;
  status: number;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  });
  if (!res.ok) {
    let code = 'HTTP_ERROR';
    let message = res.statusText;
    try {
      const body = await res.json();
      code = body?.error?.code ?? code;
      message = body?.error?.message ?? message;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, code, message);
  }
  return res.json() as Promise<T>;
}

const get = <T>(path: string) => request<T>(path);
const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  health: () => get<ApiHealth>('/health'),
  factories: () => get<Factory[]>('/factories'),
  factory: (id: string) => get<Factory>(`/factories/${id}`),
  machines: () => get<Machine[]>('/machines'),
  machine: (id: string) => get<Machine>(`/machines/${id}`),
  components: (id: string) => get<Component[]>(`/machines/${id}/components`),
  latestTelemetry: (id: string) => get<Telemetry | null>(`/machines/${id}/telemetry/latest`),
  telemetryHistory: (id: string, limit = 150) =>
    get<Telemetry[]>(`/machines/${id}/telemetry/history?limit=${limit}`),
  anomaly: (id: string) => get<Anomaly>(`/machines/${id}/anomaly`),
  trends: (id: string) => get<Trends>(`/machines/${id}/trends`),
  rules: (id: string) => get<RuleResult[]>(`/machines/${id}/rules`),
  machineHealth: (id: string) => get<MachineHealth>(`/machines/${id}/health`),
  restartRisk: (id: string) => get<RestartRisk>(`/machines/${id}/restart-risk`),
  powerCurrent: () => get<PowerStatus>('/power/current'),
  powerEvents: (limit = 50) => get<PowerEvent[]>(`/power/events?limit=${limit}`),
  powerSource: () => get<PowerSource>('/power/source'),
  powerAssets: () => get<PowerAsset[]>('/power-assets'),
  powerAsset: (id: string) => get<PowerAsset>(`/power-assets/${id}`),
  powerAssetTelemetryLatest: (id: string) =>
    get<PowerAssetTelemetry | null>(`/power-assets/${id}/telemetry/latest`),
  powerAssetTelemetryHistory: (id: string, limit = 150) =>
    get<PowerAssetTelemetry[]>(`/power-assets/${id}/telemetry/history?limit=${limit}`),
  powerAssetHealth: (id: string) => get<GeneratorHealth>(`/power-assets/${id}/health`),
  setRecommendationStatus: (id: number, status: RecommendationStatus) =>
    post<Recommendation>(`/recommendations/${id}/status`, { status }),
  recoveryCalculate: () => post<RecoveryPlan>('/recovery/calculate'),
  recoveryCurrent: () => get<RecoveryPlan | null>('/recovery/current'),
  financialImpact: () => get<FinancialImpact>('/recovery/financial-impact'),
  recommendations: () => get<Recommendation[]>('/recommendations'),
  acknowledgeRecommendation: (id: number) =>
    post<Recommendation>(`/recommendations/${id}/acknowledge`),
  simulationStatus: () => get<SimulationStatus>('/simulation/status'),
  simulationStart: (scenario?: Scenario, speed?: number) =>
    post<SimulationStatus>('/simulation/start', { scenario, speed }),
  simulationPause: () => post<SimulationStatus>('/simulation/pause'),
  simulationReset: () => post<SimulationStatus>('/simulation/reset'),
  simulationScenario: (scenario: Scenario) =>
    post<SimulationStatus>('/simulation/scenario', { scenario }),
  simulationSpeed: (speed: number) => post<SimulationStatus>('/simulation/speed', { speed }),
  incidents: (limit = 50) => get<Incident[]>(`/incidents?limit=${limit}`),
  forecastIncident: (machineId: string) => post<Incident>(`/incidents/forecast/${machineId}`),
  generateReport: (incidentId: number, recipient?: string, sendEmail = true) =>
    post<GenerateReportResponse>(`/incidents/${incidentId}/report`, { recipient, send_email: sendEmail }),
  reports: () => get<Report[]>('/reports'),
  emailReport: (reportId: number, recipient?: string) =>
    post<EmailResult>(`/reports/${reportId}/email`, { recipient }),
  reportDownloadUrl: (reportId: number) => `/api/reports/${reportId}/download`,
};
