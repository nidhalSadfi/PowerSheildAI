import { useTranslation } from 'react-i18next';
import { api } from '../api/client';
import { usePolling } from '../hooks/usePolling';
import { useFormatters } from '../hooks/useFormatters';
import { AlertBanner } from '../components/AlertBanner';
import { MetricCard } from '../components/MetricCard';

function Breakdown({ title, items }: { title: string; items: Record<string, number> }) {
  const { t } = useTranslation();
  const { formatCurrency } = useFormatters();
  const entries = Object.entries(items);
  return (
    <section className="card" aria-label={title}>
      <h2>{title}</h2>
      {entries.length ? (
        <div className="table-wrap">
          <table>
            <tbody>
              {entries.map(([key, value]) => (
                <tr key={key}>
                  <th scope="row">{t(`financial.${key}`, key)}</th>
                  <td className="mono">{formatCurrency(value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="muted">{t('common.none')}</p>
      )}
    </section>
  );
}

export function FinancialPage() {
  const { t } = useTranslation();
  const { formatCurrency } = useFormatters();
  const { data: impact, error } = usePolling(api.financialImpact, 5000);

  if (error && !impact) {
    return <AlertBanner tone="crit">{t('common.apiUnreachable')}</AlertBanner>;
  }

  return (
    <div className="stack">
      <h1>{t('financial.title')}</h1>
      <AlertBanner tone="info">{t('financial.simulatedEstimate')}</AlertBanner>

      {impact && (
        <>
          <div className="grid grid-metrics">
            <MetricCard
              label={t('financial.withoutPowershield')}
              value={formatCurrency(impact.loss_without_powershield)}
            />
            <MetricCard
              label={t('financial.withPowershield')}
              value={formatCurrency(impact.loss_with_powershield)}
            />
            <MetricCard
              label={t('financial.avoidedLoss')}
              value={formatCurrency(impact.estimated_avoided_loss)}
              sub={t('dashboard.simulatedEstimate')}
            />
          </div>

          <div className="grid grid-2">
            <Breakdown
              title={`${t('financial.breakdown')} — ${t('financial.withoutPowershield')}`}
              items={impact.breakdown_without}
            />
            <Breakdown
              title={`${t('financial.breakdown')} — ${t('financial.withPowershield')}`}
              items={impact.breakdown_with}
            />
          </div>

          <section className="card" aria-label={t('financial.assumptions')}>
            <h2>{t('financial.assumptions')}</h2>
            <ul>
              {impact.assumption_codes.map((code) => (
                <li key={code}>{t(`financial.assumption.${code}`, code)}</li>
              ))}
            </ul>
          </section>
        </>
      )}
    </div>
  );
}
