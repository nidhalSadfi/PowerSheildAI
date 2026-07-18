import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api } from '../api/client';
import { usePolling } from '../hooks/usePolling';
import { useFormatters } from '../hooks/useFormatters';
import { AlertBanner } from '../components/AlertBanner';
import { MetricCard } from '../components/MetricCard';
import { ReasonTags, RestartDecisionBadge } from '../components/badges';
import type { AllocationEntry } from '../api/types';

function EntryTable({ entries, showOrder, title }: {
  entries: AllocationEntry[];
  showOrder?: boolean;
  title: string;
}) {
  const { t } = useTranslation();
  if (!entries.length) return null;
  return (
    <section className="card" aria-label={title}>
      <h2>{title}</h2>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              {showOrder && <th scope="col">{t('recovery.order')}</th>}
              <th scope="col">{t('common.machine')}</th>
              <th scope="col">{t('common.ratedPower')}</th>
              <th scope="col">{t('common.status')}</th>
              <th scope="col">{t('recovery.explanation')}</th>
            </tr>
          </thead>
          <tbody>
            {entries.map((e) => (
              <tr key={e.machine_id}>
                {showOrder && <td className="mono">{e.start_order ?? '—'}</td>}
                <td>{e.machine_name}</td>
                <td className="mono">{e.rated_power_kw} kW</td>
                <td><RestartDecisionBadge decision={e.decision_code} /></td>
                <td>
                  <ReasonTags codes={[...e.reason_codes, ...e.dependency_warnings]} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function RecoveryPage() {
  const { t } = useTranslation();
  const { formatDateTime, formatPercent } = useFormatters();
  const { data: plan, error, refresh } = usePolling(api.recoveryCurrent, 5000);
  const [calculating, setCalculating] = useState(false);

  const calculate = async () => {
    setCalculating(true);
    try {
      await api.recoveryCalculate();
      refresh();
    } finally {
      setCalculating(false);
    }
  };

  if (error && !plan) {
    return <AlertBanner tone="crit">{t('common.apiUnreachable')}</AlertBanner>;
  }

  const monitored = plan?.selected.filter((e) => e.decision_code === 'RESTART_WITH_MONITORING') ?? [];
  const startNow = plan?.selected.filter((e) => e.decision_code !== 'RESTART_WITH_MONITORING') ?? [];
  const inspect = plan?.rejected.filter((e) => e.decision_code === 'INSPECTION_REQUIRED') ?? [];
  const blocked = plan?.rejected.filter((e) => e.decision_code === 'BLOCKED') ?? [];

  return (
    <div className="stack">
      <div className="rec-head">
        <h1 style={{ margin: 0 }}>{t('recovery.title')}</h1>
        <button type="button" className="btn" onClick={calculate} disabled={calculating}>
          {plan ? t('recovery.recalculate') : t('recovery.calculate')}
        </button>
      </div>

      {!plan && <p className="muted">{t('recovery.noPlan')}</p>}

      {plan?.status === 'NO_BACKUP_POWER_AVAILABLE' && (
        <AlertBanner tone="crit">
          <strong>{t('recovery.noBackupPower')}</strong>
          <ReasonTags codes={plan.reason_codes} />
          <ol style={{ margin: '0.5rem 0 0', paddingInlineStart: '1.2rem' }}>
            {plan.emergency_action_codes.map((code) => (
              <li key={code}>{t(`emergencyAction.${code}`, code)}</li>
            ))}
          </ol>
        </AlertBanner>
      )}

      {plan && plan.status === 'OK' && (
        <>
          <div className="grid grid-metrics">
            <MetricCard
              label={t('recovery.generatorCapacity')}
              value={`${plan.generator_capacity_kw} kW`}
            />
            <MetricCard
              label={t('recovery.usedCapacity')}
              value={`${plan.used_capacity_kw} kW`}
              sub={formatPercent(plan.used_capacity_kw / plan.generator_capacity_kw)}
            />
            <MetricCard
              label={t('recovery.remainingCapacity')}
              value={`${plan.remaining_capacity_kw} kW`}
            />
          </div>

          {plan.dependency_warnings.length > 0 && (
            <AlertBanner tone="warn">
              <strong>{t('recovery.dependencyWarnings')}</strong>
              <ReasonTags
                codes={plan.dependency_warnings.map((w) => w.split(':').pop() ?? w)}
              />
            </AlertBanner>
          )}

          <ReasonTags codes={plan.reason_codes} />

          <EntryTable entries={startNow} showOrder title={t('recovery.startNow')} />
          <EntryTable entries={monitored} showOrder title={t('recovery.startWithMonitoring')} />
          <EntryTable entries={plan.delayed} title={t('recovery.delay')} />
          <EntryTable entries={inspect} title={t('recovery.inspect')} />
          <EntryTable entries={blocked} title={t('recovery.blocked')} />

          <p className="muted small">
            {t('recovery.calculatedAt')}: {formatDateTime(plan.timestamp)}
          </p>
        </>
      )}
    </div>
  );
}
