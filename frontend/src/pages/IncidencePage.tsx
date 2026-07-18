import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api } from '../api/client';
import { usePolling } from '../hooks/usePolling';
import { useFormatters } from '../hooks/useFormatters';
import { AlertBanner } from '../components/AlertBanner';
import { Badge } from '../components/badges';
import { MetricCard } from '../components/MetricCard';
import type { EmailStatus, IncidentSeverity } from '../api/types';

const DEFAULT_RECIPIENT = 'nidhal.sadfi@gmail.com';

const SEV_TONE: Record<IncidentSeverity, 'crit' | 'warn' | 'ok'> = {
  CRITICAL: 'crit',
  WARNING: 'warn',
  INFO: 'ok',
};
const EMAIL_TONE: Record<EmailStatus, 'ok' | 'crit' | 'neutral'> = {
  SENT: 'ok',
  FAILED: 'crit',
  NOT_SENT: 'neutral',
};

export function IncidencePage() {
  const { t } = useTranslation();
  const { formatDateTime } = useFormatters();
  const { data: incidents, error } = usePolling(() => api.incidents(50));
  const { data: reports, refresh: refreshReports } = usePolling(api.reports);
  const [recipient, setRecipient] = useState(DEFAULT_RECIPIENT);
  const [busy, setBusy] = useState<number | null>(null);
  const [msg, setMsg] = useState<{ tone: 'info' | 'warn' | 'crit'; text: string } | null>(null);

  const generate = async (incidentId: number) => {
    setBusy(incidentId);
    setMsg({ tone: 'info', text: t('incidence.generating') });
    try {
      const res = await api.generateReport(incidentId, recipient.trim(), true);
      if (res.email?.ok) {
        setMsg({ tone: 'info', text: t('incidence.emailedTo', { to: recipient }) });
      } else if (res.email) {
        setMsg({ tone: 'warn', text: t('incidence.emailFailed', { detail: res.email.detail }) });
      } else {
        setMsg({ tone: 'info', text: t('incidence.generatedOnly') });
      }
      refreshReports();
    } catch (e) {
      setMsg({ tone: 'crit', text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  };

  const resend = async (reportId: number) => {
    setBusy(-reportId);
    try {
      const res = await api.emailReport(reportId, recipient.trim());
      setMsg(
        res.ok
          ? { tone: 'info', text: t('incidence.emailedTo', { to: recipient }) }
          : { tone: 'warn', text: t('incidence.emailFailed', { detail: res.detail }) },
      );
      refreshReports();
    } catch (e) {
      setMsg({ tone: 'crit', text: (e as Error).message });
    } finally {
      setBusy(null);
    }
  };

  if (error && !incidents) {
    return <AlertBanner tone="crit">{t('common.apiUnreachable')}</AlertBanner>;
  }

  const criticalCount = incidents?.filter((i) => i.severity === 'CRITICAL').length ?? 0;

  return (
    <div className="stack">
      <h1>{t('incidence.title')}</h1>
      <p className="muted">{t('incidence.intro')}</p>

      <div className="grid grid-metrics">
        <MetricCard label={t('incidence.totalIncidents')} value={incidents?.length ?? '—'} />
        <MetricCard label={t('incidence.criticalIncidents')} value={criticalCount} />
        <MetricCard label={t('incidence.reportsGenerated')} value={reports?.length ?? '—'} />
      </div>

      {msg && <AlertBanner tone={msg.tone}>{msg.text}</AlertBanner>}

      <section className="card">
        <label className="field">
          <span>{t('incidence.recipient')}</span>
          <input
            type="email"
            value={recipient}
            onChange={(e) => setRecipient(e.target.value)}
            placeholder="recipient@email"
          />
        </label>
      </section>

      <section className="card" aria-label={t('incidence.incidents')}>
        <h2>{t('incidence.incidents')}</h2>
        {incidents && incidents.length > 0 ? (
          <div className="stack">
            {incidents.map((inc) => (
              <article key={inc.id} className="incident">
                <div className="row-between">
                  <div className="row-gap">
                    <Badge tone={SEV_TONE[inc.severity]} label={inc.severity} />
                    <strong>{inc.title}</strong>
                    {inc.root_cause_code && <span className="chip">{inc.root_cause_code}</span>}
                    {inc.machine_id && <span className="chip mono">{inc.machine_id}</span>}
                  </div>
                  <button
                    type="button"
                    className="btn"
                    disabled={busy === inc.id}
                    onClick={() => generate(inc.id)}
                  >
                    {busy === inc.id ? t('incidence.working') : t('incidence.generateEmail')}
                  </button>
                </div>
                <p className="muted small">{inc.summary}</p>
                {inc.prediction && (
                  <p className="small mono">
                    {t('incidence.where')}: {String(inc.prediction.where)} · {t('incidence.eta')}:{' '}
                    {String(inc.prediction.eta_human)} · {String(inc.prediction.recommended_action)}
                  </p>
                )}
                {inc.actions.length > 0 && (
                  <div className="row-gap">
                    {inc.actions.map((a, k) => (
                      <span key={k} className="chip chip-action">⚡ {a.code}</span>
                    ))}
                  </div>
                )}
              </article>
            ))}
          </div>
        ) : (
          <p className="muted">{t('incidence.noIncidents')}</p>
        )}
      </section>

      <section className="card" aria-label={t('incidence.reports')}>
        <h2>{t('incidence.reports')}</h2>
        {reports && reports.length > 0 ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">{t('incidence.reportId')}</th>
                  <th scope="col">{t('incidence.reportTitle')}</th>
                  <th scope="col">{t('common.timestamp')}</th>
                  <th scope="col">{t('incidence.email')}</th>
                  <th scope="col">{t('incidence.actionsCol')}</th>
                </tr>
              </thead>
              <tbody>
                {reports.map((r) => (
                  <tr key={r.id}>
                    <td className="mono">#{r.id}</td>
                    <td>{r.title || `incident ${r.incident_id}`}</td>
                    <td className="mono">{formatDateTime(r.created_at)}</td>
                    <td>
                      <Badge tone={EMAIL_TONE[r.email_status]} label={r.email_status} />
                      {r.emailed_to && <span className="muted small"> {r.emailed_to}</span>}
                    </td>
                    <td className="row-gap">
                      <a
                        className="btn btn-secondary"
                        href={api.reportDownloadUrl(r.id)}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {t('incidence.download')}
                      </a>
                      <button
                        type="button"
                        className="btn"
                        disabled={busy === -r.id}
                        onClick={() => resend(r.id)}
                      >
                        {t('incidence.resend')}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="muted">{t('incidence.noReports')}</p>
        )}
      </section>
    </div>
  );
}
