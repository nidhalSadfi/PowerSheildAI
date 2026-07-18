import { useTranslation } from 'react-i18next';
import type { HealthStatus } from '../api/types';
import { StatusBadge } from './badges';

function toneFor(score: number): 'ok' | 'warn' | 'crit' {
  if (score >= 80) return 'ok';
  if (score >= 40) return 'warn';
  return 'crit';
}

interface Props {
  score: number;
  status: HealthStatus;
  label: string;
}

export function HealthGauge({ score, status, label }: Props) {
  const { t } = useTranslation();
  return (
    <div>
      <div className="rec-head">
        <h3>{label}</h3>
        <StatusBadge status={status} />
      </div>
      <div
        className="gauge"
        role="meter"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(score)}
        aria-label={`${label}: ${Math.round(score)} / 100 — ${t(`status.${status}`)}`}
      >
        <div className="gauge-bar">
          <div className={`gauge-fill ${toneFor(score)}`} style={{ width: `${score}%` }} />
        </div>
        <span className="gauge-value mono">{Math.round(score)}</span>
      </div>
    </div>
  );
}
