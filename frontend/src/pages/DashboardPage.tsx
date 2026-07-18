import { useTranslation } from 'react-i18next';
import { api } from '../api/client';
import { usePolling } from '../hooks/usePolling';
import { useMachineHealths } from '../hooks/useMachineHealths';
import { useFormatters } from '../hooks/useFormatters';
import { MetricCard } from '../components/MetricCard';
import { HealthGauge } from '../components/HealthGauge';
import { AlertBanner } from '../components/AlertBanner';
import { RecommendationCard } from '../components/RecommendationCard';
import { PowerStateBadge, SeverityBadge } from '../components/badges';
import { ActiveSourceBadge, GeneratorStateBadge } from '../components/PowerSourceCards';
import type { HealthStatus } from '../api/types';

function statusFor(score: number): HealthStatus {
  if (score >= 80) return 'HEALTHY';
  if (score >= 60) return 'MONITOR';
  if (score >= 40) return 'WARNING';
  return 'CRITICAL';
}

export function DashboardPage() {
  const { t } = useTranslation();
  const { formatCurrency, formatPercent, formatDateTime } = useFormatters();

  const { data: machines } = usePolling(api.machines);
  const { data: power } = usePolling(api.powerCurrent);
  const { data: sim } = usePolling(api.simulationStatus);
  const { data: recs } = usePolling(api.recommendations);
  const { data: impact } = usePolling(api.financialImpact, 5000);
  const { data: events } = usePolling(() => api.powerEvents(1), 5000);
  const { data: plan } = usePolling(api.recoveryCurrent, 5000);
  const { data: source } = usePolling(api.powerSource);
  const { data: assets } = usePolling(api.powerAssets);
  const { data: healths, error: apiError } = useMachineHealths(machines?.map((m) => m.id));

  if (apiError && !machines) {
    return <AlertBanner tone="crit">{t('common.apiUnreachable')}</AlertBanner>;
  }

  const healthValues = healths ? Object.values(healths) : [];
  const factoryScore = healthValues.length
    ? healthValues.reduce((acc, h) => acc + h.score, 0) / healthValues.length
    : null;

  const counts = { RUNNING: 0, STOPPED: 0, OFFLINE: 0 };
  machines?.forEach((m) => { counts[m.status] += 1; });

  const generatorMode = power?.state === 'GENERATOR_MODE';
  const utilization = plan && plan.generator_capacity_kw > 0
    ? plan.used_capacity_kw / plan.generator_capacity_kw
    : null;
  const activeRec = recs?.[0] ?? null;
  const latestEvent = events?.[0] ?? null;
  const productAtRisk = impact?.breakdown_without?.product_loss ?? 0;
  const generator = assets?.find((a) => a.asset_type === 'GENERATOR');
  const grid = assets?.find((a) => a.asset_type === 'GRID');
  const startupProgress = generator?.state_duration_s
    && (generator.status === 'STARTING' || generator.status === 'STABILIZING')
    ? Math.min(1, generator.state_elapsed_s / generator.state_duration_s)
    : null;

  return (
    <div className="stack">
      <h1>{t('dashboard.title')}</h1>

      <div className="grid grid-metrics">
        <div className="card metric-card">
          {factoryScore != null ? (
            <HealthGauge
              score={factoryScore}
              status={statusFor(factoryScore)}
              label={t('dashboard.factoryHealth')}
            />
          ) : (
            <>
              <div className="metric-label">{t('dashboard.factoryHealth')}</div>
              <div className="metric-value">{t('common.loading')}</div>
            </>
          )}
        </div>
        <MetricCard
          label={t('powerAssets.activeSource')}
          value={source ? <ActiveSourceBadge source={source} /> : t('common.loading')}
          sub={source?.last_transition_at
            ? `${t('powerAssets.lastTransition')}: ${formatDateTime(source.last_transition_at)}`
            : undefined}
        />
        <MetricCard
          label={t('dashboard.gridStatus')}
          value={power ? <PowerStateBadge state={power.state} /> : t('common.loading')}
          sub={grid?.available
            ? `${grid.voltage_v?.toFixed(0) ?? '—'} V · ${grid.frequency_hz?.toFixed(1) ?? '—'} Hz`
            : t('powerAssets.unavailable')}
        />
        <MetricCard
          label={t('dashboard.generatorStatus')}
          value={generator ? <GeneratorStateBadge state={generator.status} /> :
            (generatorMode ? t('dashboard.generatorOn') : t('dashboard.generatorOff'))}
          sub={startupProgress != null
            ? `${t('powerAssets.startupProgress')}: ${formatPercent(startupProgress)}`
            : generator?.fuel_level_percent != null
              ? `${t('powerAssets.fuel')}: ${formatPercent(generator.fuel_level_percent / 100)}`
              : undefined}
        />
        <MetricCard
          label={t('powerAssets.load')}
          value={generator
            ? `${(generator.current_load_kw ?? 0).toFixed(0)} / ${(generator.rated_power_kw ?? 0).toFixed(0)} kW`
            : t('common.loading')}
          sub={utilization != null && generatorMode
            ? `${t('dashboard.generatorUtilization')}: ${formatPercent(utilization)}`
            : generator?.remaining_capacity_kw != null
              ? `${t('recovery.remainingCapacity')}: ${generator.remaining_capacity_kw.toFixed(0)} kW`
              : undefined}
        />
        <MetricCard
          label={t('dashboard.activeScenario')}
          value={sim ? t(`scenario.${sim.scenario}`) : t('common.loading')}
          sub={sim ? (sim.running ? t('simulator.running') : t('simulator.paused')) : undefined}
        />
        <MetricCard
          label={t('dashboard.machineCounts')}
          value={
            <span className="small" style={{ display: 'flex', gap: '0.6rem', flexWrap: 'wrap' }}>
              <span>{counts.RUNNING} {t('machineStatus.RUNNING')}</span>
              <span>{counts.STOPPED} {t('machineStatus.STOPPED')}</span>
              <span>{counts.OFFLINE} {t('machineStatus.OFFLINE')}</span>
            </span>
          }
        />
        <MetricCard
          label={t('dashboard.productValueAtRisk')}
          value={formatCurrency(productAtRisk)}
          sub={t('dashboard.simulatedEstimate')}
        />
        <MetricCard
          label={t('dashboard.estimatedAvoidedLoss')}
          value={impact ? formatCurrency(impact.estimated_avoided_loss) : t('common.loading')}
          sub={t('dashboard.simulatedEstimate')}
        />
      </div>

      <div className="grid grid-2">
        <section className="card" aria-label={t('dashboard.activeRecommendation')}>
          <h2>{t('dashboard.activeRecommendation')}</h2>
          {activeRec ? (
            <RecommendationCard
              recommendation={activeRec}
              machineName={machines?.find((m) => m.id === activeRec.machine_id)?.name}
            />
          ) : (
            <p className="muted">{t('dashboard.noRecommendation')}</p>
          )}
        </section>

        <section className="card" aria-label={t('dashboard.latestPowerEvent')}>
          <h2>{t('dashboard.latestPowerEvent')}</h2>
          {latestEvent ? (
            <div className="stack" style={{ gap: '0.5rem' }}>
              <div className="rec-head">
                <PowerStateBadge state={latestEvent.event_type} />
                <SeverityBadge severity={latestEvent.severity} />
              </div>
              <span className="muted small">
                {t('powerPage.started')}: {formatDateTime(latestEvent.started_at)}
              </span>
              {latestEvent.ended_at ? (
                <span className="muted small">
                  {t('powerPage.ended')}: {formatDateTime(latestEvent.ended_at)}
                </span>
              ) : (
                <span className="muted small">{t('powerPage.ongoing')}</span>
              )}
            </div>
          ) : (
            <p className="muted">{t('dashboard.noPowerEvent')}</p>
          )}
        </section>
      </div>
    </div>
  );
}
