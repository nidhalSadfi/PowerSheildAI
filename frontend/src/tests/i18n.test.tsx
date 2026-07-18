import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it } from 'vitest';
import i18n, { LANGUAGE_STORAGE_KEY } from '../i18n';
import { Sidebar } from '../components/Sidebar';
import { Header } from '../components/Header';
import { ThemeProvider } from '../theme/ThemeProvider';
import { RestartDecisionBadge } from '../components/badges';

function renderShell() {
  return render(
    <ThemeProvider>
      <MemoryRouter>
        <Header />
        <Sidebar />
      </MemoryRouter>
    </ThemeProvider>,
  );
}

beforeEach(async () => {
  window.localStorage.clear();
  await i18n.changeLanguage('en');
});

describe('language switching', () => {
  it('renders English navigation by default', () => {
    renderShell();
    expect(screen.getByText('Dashboard')).toBeInTheDocument();
    expect(screen.getByText('Recovery Plan')).toBeInTheDocument();
    expect(screen.getByText('Power Events')).toBeInTheDocument();
    expect(screen.getByText('Simulated Data')).toBeInTheDocument();
  });

  it('switches navigation to French immediately without reload', async () => {
    const user = userEvent.setup();
    renderShell();
    await user.selectOptions(screen.getByLabelText('Language'), 'fr');

    expect(screen.getByText('Tableau de bord')).toBeInTheDocument();
    expect(screen.getByText('Plan de reprise')).toBeInTheDocument();
    expect(screen.getByText('Événements électriques')).toBeInTheDocument();
    expect(screen.getByText('Vue de l’usine')).toBeInTheDocument();
    expect(screen.getByText('Simulateur')).toBeInTheDocument();
    expect(screen.getByText('Données simulées')).toBeInTheDocument();
  });

  it('persists the language preference in localStorage', async () => {
    const user = userEvent.setup();
    renderShell();
    await user.selectOptions(screen.getByLabelText('Language'), 'fr');
    expect(window.localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBe('fr');
  });

  it('translates recovery decision codes', async () => {
    render(<RestartDecisionBadge decision="INSPECTION_REQUIRED" />);
    expect(screen.getByText('Inspection Required')).toBeInTheDocument();

    await i18n.changeLanguage('fr');
    render(<RestartDecisionBadge decision="SAFE_TO_RESTART" />);
    expect(screen.getByText('Redémarrage autorisé')).toBeInTheDocument();
  });
});
