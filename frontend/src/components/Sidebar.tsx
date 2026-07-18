import { NavLink } from 'react-router-dom';
import { useTranslation } from 'react-i18next';

const LINKS = [
  { to: '/', key: 'dashboard' },
  { to: '/incidence', key: 'incidence' },
  { to: '/factory', key: 'factory' },
  { to: '/machines/compressor-b', key: 'compressorB' },
  { to: '/power', key: 'power' },
  { to: '/recovery', key: 'recovery' },
  { to: '/simulator', key: 'simulator' },
  { to: '/financial', key: 'financial' },
  { to: '/settings', key: 'settings' },
] as const;

export function Sidebar() {
  const { t } = useTranslation();
  return (
    <aside className="sidebar">
      <nav aria-label={t('nav.mainNavigation')}>
        {LINKS.map(({ to, key }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            className={({ isActive }) => (isActive ? 'active' : undefined)}
          >
            {t(`nav.${key}`)}
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
