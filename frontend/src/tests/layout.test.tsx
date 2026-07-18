import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it } from 'vitest';
import i18n from '../i18n';
import { Sidebar } from '../components/Sidebar';
import { StatusBadge } from '../components/badges';
import { HealthGauge } from '../components/HealthGauge';

beforeEach(async () => {
  window.localStorage.clear();
  await i18n.changeLanguage('en');
});

describe('layout and accessibility', () => {
  it('renders all eight pages in the navigation', () => {
    render(<MemoryRouter><Sidebar /></MemoryRouter>);
    const nav = screen.getByRole('navigation');
    expect(within(nav).getAllByRole('link')).toHaveLength(8);
  });

  it('status badges expose text, not only color', () => {
    render(<StatusBadge status="CRITICAL" />);
    expect(screen.getByText('Critical')).toBeInTheDocument();
  });

  it('health gauge is an accessible meter', () => {
    render(<HealthGauge score={42.4} status="WARNING" label="Machine health" />);
    const meter = screen.getByRole('meter');
    expect(meter).toHaveAttribute('aria-valuenow', '42');
    expect(meter.getAttribute('aria-label')).toContain('Machine health');
  });
});
