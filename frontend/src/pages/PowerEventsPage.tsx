import { useTranslation } from 'react-i18next';
import { api } from '../api/client';
import { usePolling } from '../hooks/usePolling';
import { useFormatters } from '../hooks/useFormatters';
import { AlertBanner } from '../components/AlertBanner';
import { PowerStateBadge, SeverityBadge } from '../components/badges';
import { MetricCard } from '../components/MetricCard';

export function PowerEventsPage() {
  const { t } = useTranslation();
  const { formatDateTime, formatNumber } = useFormatters();
  const { data: current, error } = usePolling(api.powerCurrent);
  const { data: events } = usePolling(() => api.powerEvents(50));

  if (error && !current) {
    return <AlertBanner tone="crit">{t('common.apiUnreachable')}</AlertBanner>;
  }

  return (
    <div className="stack">
      <h1>{t('powerPage.title')}</h1>

      <div className="grid grid-metrics">
        <MetricCard
          label={t('powerPage.currentState')}
          value={current ? <PowerStateBadge state={current.state} /> : t('common.loading')}
          sub={current?.bus_voltage_v != null
            ? `${t('metric.busVoltage')}: ${formatNumber(current.bus_voltage_v)} V`
            : undefined}
        />
      </div>

      <section className="card" aria-label={t('powerPage.eventHistory')}>
        <h2>{t('powerPage.eventHistory')}</h2>
        {events && events.length > 0 ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">{t('powerPage.type')}</th>
                  <th scope="col">{t('common.status')}</th>
                  <th scope="col">{t('powerPage.started')}</th>
                  <th scope="col">{t('powerPage.ended')}</th>
                  <th scope="col">{t('powerPage.duration')}</th>
                  <th scope="col">{t('powerPage.minVoltage')}</th>
                  <th scope="col">{t('powerPage.affectedMachines')}</th>
                </tr>
              </thead>
              <tbody>
                {events.map((e) => (
                  <tr key={e.id}>
                    <td><PowerStateBadge state={e.event_type} /></td>
                    <td><SeverityBadge severity={e.severity} /></td>
                    <td className="mono">{formatDateTime(e.started_at)}</td>
                    <td className="mono">
                      {e.ended_at ? formatDateTime(e.ended_at) : t('powerPage.ongoing')}
                    </td>
                    <td className="mono">
                      {e.duration_s != null
                        ? `${formatNumber(e.duration_s)} ${t('powerPage.seconds')}`
                        : '—'}
                    </td>
                    <td className="mono">
                      {e.min_voltage_v != null ? `${formatNumber(e.min_voltage_v)} V` : '—'}
                    </td>
                    <td className="mono">{e.affected_machine_ids.length}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="muted">{t('powerPage.noEvents')}</p>
        )}
      </section>
    </div>
  );
}
