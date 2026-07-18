import { useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { api } from '../api/client';
import { usePolling } from '../hooks/usePolling';
import { useFormatters } from '../hooks/useFormatters';
import { HealthGauge } from '../components/HealthGauge';
import { MetricCard } from '../components/MetricCard';
import { AlertBanner } from '../components/AlertBanner';
import { ChartCard, type ChartPoint } from '../components/ChartCard';
import { RecommendationCard } from '../components/RecommendationCard';
import {
  Badge, ReasonTags, RestartDecisionBadge, SeverityBadge, StatusBadge,
} from '../components/badges';
import type { Telemetry } from '../api/types';

const CHARTS: Array<{ key: keyof Telemetry; metric: string; unit: string; series: number }> = [
  { key: 'voltage_v', metric: 'voltage', unit: 'V', series: 0 },
  { key: 'current_a', metric: 'current', unit: 'A', series: 1 },
  { key: 'motor_temperature_c', metric: 'temperature', unit: '°C', series: 2 },
  { key: 'bearing_vibration_mm_s', metric: 'vibration', unit: 'mm/s', series: 3 },
  { key: 'cooling_pressure_bar', metric: 'pressure', unit: 'bar', series: 4 },
];

export function MachineDetailsPage() {
  const { machineId = 'compressor-b' } = useParams();
  const { t } = useTranslation();
  const { formatNumber, formatDateTime } = useFormatters();

  const { data: machine, error } = usePolling(() => api.machine(machineId), 10_000);
  const { data: health } = usePolling(() => api.machineHealth(machineId));
  const { data: risk } = usePolling(() => api.restartRisk(machineId));
  const { data: anomaly } = usePolling(() => api.anomaly(machineId));
  const { data: trends } = usePolling(() => api.trends(machineId));
  const { data: rules } = usePolling(() => api.rules(machineId));
  const { data: latest } = usePolling(() => api.latestTelemetry(machineId));
  const { data: history } = usePolling(() => api.telemetryHistory(machineId, 150));
  const { data: recs } = usePolling(api.recommendations, 5000);

  if (error) {
    return <AlertBanner tone="crit">{t('common.apiUnreachable')}</AlertBanner>;
  }

  const bearing = health?.components.find((c) => c.component_type === 'BEARING');
  const machineRec = recs?.find((r) => r.machine_id === machineId) ?? null;

  const chartData = (key: keyof Telemetry): ChartPoint[] =>
    (history ?? []).map((h) => ({ timestamp: h.timestamp, value: h[key] as number | null }));

  return (
    <div className="stack">
      <h1>{machine?.name ?? t('machinePage.title')}</h1>

      <div className="grid grid-metrics">
        <div className="card metric-card">
          {health ? (
            <HealthGauge score={health.score} status={health.status}
              label={t('machinePage.machineHealth')} />
          ) : (
            <div className="metric-label">{t('common.loading')}</div>
          )}
        </div>
        <div className="card metric-card">
          {bearing ? (
            <HealthGauge score={bearing.score} status={bearing.status}
              label={t('machinePage.bearingHealth')} />
          ) : (
            <>
              <div className="metric-label">{t('machinePage.bearingHealth')}</div>
              <div className="metric-value">{t('common.notAvailable')}</div>
            </>
          )}
        </div>
        <MetricCard
          label={t('machinePage.restartRisk')}
          value={risk ? <RestartDecisionBadge decision={risk.decision_code} /> : t('common.loading')}
          sub={risk ? `${t('metric.riskScore')}: ${formatNumber(risk.risk_score)} / 100` : undefined}
        />
        <MetricCard
          label={t('machinePage.anomalyScore')}
          value={
            anomaly?.status === 'OK' && anomaly.anomaly_score != null
              ? formatNumber(anomaly.anomaly_score)
              : anomaly?.status === 'MODEL_UNAVAILABLE'
                ? t('common.notAvailable')
                : '…'
          }
          sub={
            anomaly?.status === 'MODEL_UNAVAILABLE'
              ? t('machinePage.modelUnavailable')
              : anomaly?.is_anomaly
                ? t('machinePage.anomalyDetected')
                : anomaly?.model_version
                  ? `${t('machinePage.modelVersion')}: ${anomaly.model_version}`
                  : undefined
          }
        />
      </div>

      <div className="grid grid-2">
        <section className="card" aria-label={t('machinePage.latestTelemetry')}>
          <h2>{t('machinePage.latestTelemetry')}</h2>
          {latest ? (
            <div className="table-wrap">
              <table>
                <tbody>
                  <tr><th scope="row">{t('metric.voltage')}</th>
                    <td className="mono">{formatNumber(latest.voltage_v)} V</td></tr>
                  <tr><th scope="row">{t('metric.current')}</th>
                    <td className="mono">{formatNumber(latest.current_a)} A</td></tr>
                  <tr><th scope="row">{t('metric.temperature')}</th>
                    <td className="mono">{latest.motor_temperature_c != null
                      ? `${formatNumber(latest.motor_temperature_c)} °C` : t('common.notAvailable')}</td></tr>
                  <tr><th scope="row">{t('metric.vibration')}</th>
                    <td className="mono">{latest.bearing_vibration_mm_s != null
                      ? `${formatNumber(latest.bearing_vibration_mm_s)} mm/s` : t('common.notAvailable')}</td></tr>
                  <tr><th scope="row">{t('metric.pressure')}</th>
                    <td className="mono">{latest.cooling_pressure_bar != null
                      ? `${formatNumber(latest.cooling_pressure_bar)} bar` : t('common.notAvailable')}</td></tr>
                  <tr><th scope="row">{t('common.lastUpdated')}</th>
                    <td className="mono">{formatDateTime(latest.timestamp)}</td></tr>
                </tbody>
              </table>
            </div>
          ) : (
            <p className="muted">{t('machinePage.noTelemetry')}</p>
          )}
        </section>

        <section className="card" aria-label={t('machinePage.trendIndicators')}>
          <h2>{t('machinePage.trendIndicators')}</h2>
          {trends ? (
            <div className="stack" style={{ gap: '0.5rem' }}>
              <div className="rec-head">
                <span>{t('machinePage.sustainedDegradation')}</span>
                <Badge tone={trends.sustained_degradation ? 'crit' : 'ok'}
                  label={trends.sustained_degradation ? t('status.WARNING') : t('status.HEALTHY')} />
              </div>
              <div className="rec-head">
                <span>{t('machinePage.vibrationSlope')}</span>
                <span className="mono">
                  {trends.vibration_slope_per_s != null
                    ? `${trends.vibration_slope_per_s.toFixed(4)} mm/s ${t('machinePage.perSecond')}`
                    : t('common.notAvailable')}
                </span>
              </div>
              <div className="rec-head">
                <span>{t('machinePage.temperatureSlope')}</span>
                <span className="mono">
                  {trends.temperature_slope_per_s != null
                    ? `${trends.temperature_slope_per_s.toFixed(4)} °C ${t('machinePage.perSecond')}`
                    : t('common.notAvailable')}
                </span>
              </div>
              <div className="rec-head">
                <span>{t('machinePage.consecutiveAnomalies')}</span>
                <span className="mono">{trends.consecutive_anomaly_count}</span>
              </div>
            </div>
          ) : (
            <p className="muted">{t('common.loading')}</p>
          )}
        </section>

        <section className="card" aria-label={t('machinePage.triggeredRules')}>
          <h2>{t('machinePage.triggeredRules')}</h2>
          {rules && rules.length > 0 ? (
            <div className="stack" style={{ gap: '0.4rem' }}>
              {rules.map((r) => (
                <div className="rec-head" key={r.rule_code}>
                  <span>{t(`rule.${r.rule_code}`, r.rule_code)}</span>
                  <SeverityBadge severity={r.severity} />
                </div>
              ))}
            </div>
          ) : (
            <p className="muted">{t('machinePage.noRules')}</p>
          )}
        </section>

        <section className="card" aria-label={t('machinePage.healthExplanation')}>
          <h2>{t('machinePage.healthExplanation')}</h2>
          {health ? (
            <div className="stack" style={{ gap: '0.5rem' }}>
              {health.limiting_component && (
                <div className="rec-head">
                  <span>{t('machinePage.limitingComponent')}</span>
                  <strong>{t(`component.${health.limiting_component}`, health.limiting_component)}</strong>
                </div>
              )}
              <h3>{t('machinePage.componentHealth')}</h3>
              {health.components.map((c) => (
                <div className="rec-head" key={c.component_id}>
                  <span>{t(`component.${c.component_type}`, c.name)}</span>
                  <span style={{ display: 'inline-flex', gap: '0.4rem', alignItems: 'center' }}>
                    <span className="mono">{Math.round(c.score)}</span>
                    <StatusBadge status={c.status} />
                  </span>
                </div>
              ))}
              <h3>{t('machinePage.penaltyBreakdown')}</h3>
              <ReasonTags codes={health.reason_codes} />
            </div>
          ) : (
            <p className="muted">{t('common.loading')}</p>
          )}
        </section>
      </div>

      {machineRec && (
        <section aria-label={t('machinePage.recommendation')}>
          <h2>{t('machinePage.recommendation')}</h2>
          <RecommendationCard recommendation={machineRec} machineName={machine?.name} />
        </section>
      )}

      <section aria-label={t('machinePage.charts')}>
        <h2>{t('machinePage.charts')}</h2>
        <div className="grid grid-charts">
          {CHARTS.map((c) => (
            <ChartCard
              key={c.key}
              title={t(`metric.${c.metric}`)}
              unit={c.unit}
              data={chartData(c.key)}
              seriesIndex={c.series}
            />
          ))}
        </div>
      </section>
    </div>
  );
}
