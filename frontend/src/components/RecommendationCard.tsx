import { useTranslation } from 'react-i18next';
import type { Recommendation } from '../api/types';
import { ReasonTags, RestartDecisionBadge, SeverityBadge } from './badges';
import { useFormatters } from '../hooks/useFormatters';

interface Props {
  recommendation: Recommendation;
  machineName?: string;
  onAcknowledge?: (id: number) => void;
}

export function RecommendationCard({ recommendation: rec, machineName, onAcknowledge }: Props) {
  const { t } = useTranslation();
  const { formatDateTime } = useFormatters();

  return (
    <div className={`card rec-card sev-${rec.severity}`}>
      <div className="rec-head">
        <strong>{machineName ?? rec.machine_id ?? t('common.machine')}</strong>
        <span style={{ display: 'inline-flex', gap: '0.35rem', flexWrap: 'wrap' }}>
          <SeverityBadge severity={rec.severity} />
          <RestartDecisionBadge decision={rec.decision_code} />
        </span>
      </div>
      <p style={{ margin: '0.5rem 0 0' }}>{t(`action.${rec.action_code}`, rec.action_code)}</p>
      {rec.consequence_code && (
        <p className="muted small" style={{ margin: '0.25rem 0 0' }}>
          {t(`consequence.${rec.consequence_code}`, rec.consequence_code)}
        </p>
      )}
      <ReasonTags codes={rec.reason_codes} />
      <div className="rec-head" style={{ marginTop: '0.6rem' }}>
        <span className="muted small">{formatDateTime(rec.created_at)}</span>
        {onAcknowledge && !rec.acknowledged && (
          <button type="button" className="btn btn-secondary" onClick={() => onAcknowledge(rec.id)}>
            {t('common.acknowledge')}
          </button>
        )}
        {rec.acknowledged && <span className="muted small">{t('common.acknowledged')}</span>}
      </div>
    </div>
  );
}
