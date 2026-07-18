import { useTranslation } from 'react-i18next';
import { api } from '../api/client';
import { usePolling } from '../hooks/usePolling';
import { useTheme, type ThemeName } from '../theme/ThemeProvider';
import { Badge } from '../components/badges';

export function SettingsPage() {
  const { t, i18n } = useTranslation();
  const { theme, setTheme } = useTheme();
  const { data: health } = usePolling(api.health, 10_000);

  return (
    <div className="stack" style={{ maxWidth: 640 }}>
      <h1>{t('settings.title')}</h1>

      <section className="card stack" aria-label={t('settings.title')} style={{ gap: '0.9rem' }}>
        <label className="rec-head">
          <span>{t('settings.language')}</span>
          <select
            aria-label={t('settings.language')}
            value={i18n.language.startsWith('fr') ? 'fr' : 'en'}
            onChange={(e) => i18n.changeLanguage(e.target.value)}
          >
            <option value="en">{t('header.english')}</option>
            <option value="fr">{t('header.french')}</option>
          </select>
        </label>
        <label className="rec-head">
          <span>{t('settings.theme')}</span>
          <select
            aria-label={t('settings.theme')}
            value={theme}
            onChange={(e) => setTheme(e.target.value as ThemeName)}
          >
            <option value="morning">{t('header.themeMorning')}</option>
            <option value="black">{t('header.themeBlack')}</option>
          </select>
        </label>
      </section>

      <section className="card stack" aria-label={t('settings.apiStatus')} style={{ gap: '0.6rem' }}>
        <div className="rec-head">
          <span>{t('settings.apiStatus')}</span>
          <Badge tone={health?.status === 'ok' ? 'ok' : 'crit'}
            label={health?.status === 'ok' ? 'OK' : t('common.apiUnreachable')} />
        </div>
        <div className="rec-head">
          <span>{t('settings.modelAvailable')}</span>
          <Badge tone={health?.model_available ? 'ok' : 'warn'}
            label={health?.model_available
              ? `${t('settings.modelVersion')}: ${health.model_version}`
              : t('common.notAvailable')} />
        </div>
      </section>

      <section className="card" aria-label={t('settings.about')}>
        <h2>{t('settings.about')}</h2>
        <p>{t('settings.aboutText')}</p>
        <p className="muted small">{t('app.disclaimer')}</p>
      </section>
    </div>
  );
}
