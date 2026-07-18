import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api } from '../api/client';
import { usePolling } from '../hooks/usePolling';
import { AlertBanner } from '../components/AlertBanner';
import { MetricCard } from '../components/MetricCard';
import { Badge } from '../components/badges';
import type { Scenario } from '../api/types';

const SCENARIOS: Scenario[] = [
  'NORMAL', 'EARLY_BEARING_DEGRADATION', 'ADVANCED_BEARING_DEGRADATION',
  'UNDERVOLTAGE', 'OUTAGE', 'POWER_RESTORED', 'GENERATOR_MODE',
  'GENERATOR_NORMAL', 'GENERATOR_START_FAILURE', 'GENERATOR_LOW_FUEL',
  'GENERATOR_OVERLOAD', 'GENERATOR_UNSTABLE_OUTPUT', 'GENERATOR_OVERHEATING',
  'GENERATOR_UNAVAILABLE',
];
const SPEEDS = [0.5, 1, 2, 5, 10];

export function SimulatorPage() {
  const { t } = useTranslation();
  const { data: status, error, refresh } = usePolling(api.simulationStatus);
  const [busy, setBusy] = useState(false);

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    try {
      await fn();
      refresh();
    } finally {
      setBusy(false);
    }
  };

  if (error && !status) {
    return <AlertBanner tone="crit">{t('common.apiUnreachable')}</AlertBanner>;
  }

  return (
    <div className="stack">
      <h1>{t('simulator.title')}</h1>
      <AlertBanner tone="info">{t('simulator.disclaimer')}</AlertBanner>

      <div className="grid grid-metrics">
        <MetricCard
          label={t('common.status')}
          value={status
            ? <Badge tone={status.running ? 'ok' : 'neutral'}
                label={status.running ? t('simulator.running') : t('simulator.paused')} />
            : t('common.loading')}
          sub={status ? `${t('simulator.ticks')}: ${status.tick_count}` : undefined}
        />
        <MetricCard
          label={t('simulator.currentScenario')}
          value={status ? t(`scenario.${status.scenario}`) : '…'}
        />
        <MetricCard
          label={t('simulator.degradation')}
          value={status ? `${Math.round(status.degradation_level * 100)} %` : '…'}
        />
        <MetricCard
          label={t('simulator.speed')}
          value={status ? `× ${status.speed}` : '…'}
        />
      </div>

      <section className="card stack" aria-label={t('simulator.title')} style={{ gap: '0.8rem' }}>
        <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
          <button type="button" className="btn" disabled={busy || status?.running}
            onClick={() => act(() => api.simulationStart())}>
            {t('simulator.start')}
          </button>
          <button type="button" className="btn btn-secondary" disabled={busy || !status?.running}
            onClick={() => act(api.simulationPause)}>
            {t('simulator.pause')}
          </button>
          <button type="button" className="btn btn-danger" disabled={busy}
            onClick={() => act(api.simulationReset)}>
            {t('simulator.reset')}
          </button>
        </div>
        <p className="muted small">{t('simulator.resetConfirm')}</p>

        <div style={{ display: 'flex', gap: '1rem', flexWrap: 'wrap' }}>
          <label>
            <span className="muted small" style={{ display: 'block' }}>
              {t('simulator.selectScenario')}
            </span>
            <select
              aria-label={t('simulator.selectScenario')}
              value={status?.scenario ?? 'NORMAL'}
              disabled={busy}
              onChange={(e) => act(() => api.simulationScenario(e.target.value as Scenario))}
            >
              {SCENARIOS.map((s) => (
                <option key={s} value={s}>{t(`scenario.${s}`)}</option>
              ))}
            </select>
          </label>
          <label>
            <span className="muted small" style={{ display: 'block' }}>{t('simulator.speed')}</span>
            <select
              aria-label={t('simulator.speed')}
              value={String(status?.speed ?? 1)}
              disabled={busy}
              onChange={(e) => act(() => api.simulationSpeed(Number(e.target.value)))}
            >
              {SPEEDS.map((s) => (
                <option key={s} value={String(s)}>× {s}</option>
              ))}
            </select>
          </label>
        </div>
      </section>
    </div>
  );
}
