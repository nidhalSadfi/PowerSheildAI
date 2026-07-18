import { useTranslation } from 'react-i18next';
import type { HealthStatus, MachineStatus, PowerState, RestartDecision, Severity } from '../api/types';

type Tone = 'ok' | 'warn' | 'crit' | 'info' | 'neutral';

/** Base badge: never communicates status via color alone (dot + text). */
export function Badge({ tone, label }: { tone: Tone; label: string }) {
  return (
    <span className={`badge badge-${tone}`}>
      <span className="dot" aria-hidden="true" />
      {label}
    </span>
  );
}

const HEALTH_TONES: Record<HealthStatus, Tone> = {
  HEALTHY: 'ok', MONITOR: 'info', WARNING: 'warn', CRITICAL: 'crit',
};

export function StatusBadge({ status }: { status: HealthStatus }) {
  const { t } = useTranslation();
  return <Badge tone={HEALTH_TONES[status] ?? 'neutral'} label={t(`status.${status}`)} />;
}

const MACHINE_TONES: Record<MachineStatus, Tone> = {
  RUNNING: 'ok', STOPPED: 'warn', OFFLINE: 'crit',
};

export function MachineStatusBadge({ status }: { status: MachineStatus }) {
  const { t } = useTranslation();
  return <Badge tone={MACHINE_TONES[status] ?? 'neutral'} label={t(`machineStatus.${status}`)} />;
}

const POWER_TONES: Record<PowerState, Tone> = {
  NORMAL: 'ok', VOLTAGE_SAG: 'warn', BROWNOUT: 'warn',
  OUTAGE: 'crit', POWER_RESTORED: 'info', GENERATOR_MODE: 'info',
};

export function PowerStateBadge({ state }: { state: PowerState }) {
  const { t } = useTranslation();
  return <Badge tone={POWER_TONES[state] ?? 'neutral'} label={t(`power.${state}`)} />;
}

const DECISION_TONES: Record<string, Tone> = {
  SAFE_TO_RESTART: 'ok', RESTART_WITH_MONITORING: 'info',
  INSPECTION_REQUIRED: 'warn', BLOCKED: 'crit', DELAY_START: 'neutral',
};

export function RestartDecisionBadge({ decision }: { decision: RestartDecision | string }) {
  const { t } = useTranslation();
  return <Badge tone={DECISION_TONES[decision] ?? 'neutral'} label={t(`decision.${decision}`)} />;
}

const SEVERITY_TONES: Record<Severity, Tone> = {
  LOW: 'ok', MEDIUM: 'warn', HIGH: 'crit', CRITICAL: 'crit',
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  const { t } = useTranslation();
  return <Badge tone={SEVERITY_TONES[severity] ?? 'neutral'} label={t(`severity.${severity}`)} />;
}

export function ReasonTags({ codes, ns = 'reason' }: { codes: string[]; ns?: string }) {
  const { t } = useTranslation();
  if (!codes.length) return null;
  return (
    <ul className="reason-list" style={{ listStyle: 'none', margin: 0, padding: 0 }}>
      {codes.map((code) => (
        <li key={code}>
          <span className="badge badge-neutral">{t(`${ns}.${code}`, code)}</span>
        </li>
      ))}
    </ul>
  );
}
