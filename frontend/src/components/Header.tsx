import { useTranslation } from 'react-i18next';
import { usePolling } from '../hooks/usePolling';
import { api } from '../api/client';
import { useTheme, type ThemeName } from '../theme/ThemeProvider';
import { Badge } from './badges';

export function Header() {
  const { t, i18n } = useTranslation();
  const { theme, setTheme } = useTheme();
  const { data: factories } = usePolling(api.factories, 30_000);
  const { data: recs } = usePolling(api.recommendations);
  const factory = factories?.[0];
  const unacknowledged = recs?.length ?? 0;

  return (
    <header className="app-header">
      <div className="app-logo">
        <span className="bolt" aria-hidden="true">⚡</span>
        <span>{t('app.title')}</span>
      </div>
      {factory && <span className="header-factory">{factory.name}</span>}
      <Badge tone="info" label={t('app.simulatedData')} />
      <div className="header-spacer" />
      <div className="header-controls">
        <span
          className="badge badge-neutral"
          aria-label={`${t('app.notifications')}: ${unacknowledged}`}
          title={t('app.notifications')}
        >
          🔔 {unacknowledged}
        </span>
        <label>
          <span className="muted small" style={{ marginRight: 4 }}>{t('header.language')}</span>
          <select
            aria-label={t('header.language')}
            value={i18n.language.startsWith('fr') ? 'fr' : 'en'}
            onChange={(e) => i18n.changeLanguage(e.target.value)}
          >
            <option value="en">{t('header.english')}</option>
            <option value="fr">{t('header.french')}</option>
          </select>
        </label>
        <label>
          <span className="muted small" style={{ marginRight: 4 }}>{t('header.theme')}</span>
          <select
            aria-label={t('header.theme')}
            value={theme}
            onChange={(e) => setTheme(e.target.value as ThemeName)}
          >
            <option value="morning">{t('header.themeMorning')}</option>
            <option value="black">{t('header.themeBlack')}</option>
          </select>
        </label>
      </div>
    </header>
  );
}
