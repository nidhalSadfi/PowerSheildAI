import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it } from 'vitest';
import { THEME_STORAGE_KEY, ThemeProvider, useTheme } from '../theme/ThemeProvider';

function Probe() {
  const { theme, setTheme } = useTheme();
  return (
    <div>
      <span data-testid="current-theme">{theme}</span>
      <button type="button" onClick={() => setTheme('black')}>to-black</button>
      <button type="button" onClick={() => setTheme('morning')}>to-morning</button>
    </div>
  );
}

beforeEach(() => {
  window.localStorage.clear();
  delete document.documentElement.dataset.theme;
});

describe('themes', () => {
  it('defaults to the morning theme', () => {
    render(<ThemeProvider><Probe /></ThemeProvider>);
    expect(screen.getByTestId('current-theme')).toHaveTextContent('morning');
    expect(document.documentElement.dataset.theme).toBe('morning');
  });

  it('switches to black without reload and applies it to the document', async () => {
    const user = userEvent.setup();
    render(<ThemeProvider><Probe /></ThemeProvider>);
    await user.click(screen.getByText('to-black'));
    expect(screen.getByTestId('current-theme')).toHaveTextContent('black');
    expect(document.documentElement.dataset.theme).toBe('black');
  });

  it('persists the preference under powershield-theme', async () => {
    const user = userEvent.setup();
    render(<ThemeProvider><Probe /></ThemeProvider>);
    await user.click(screen.getByText('to-black'));
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('black');
  });

  it('restores a stored theme on mount', () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, 'black');
    render(<ThemeProvider><Probe /></ThemeProvider>);
    expect(screen.getByTestId('current-theme')).toHaveTextContent('black');
    expect(document.documentElement.dataset.theme).toBe('black');
  });

  it('ignores invalid stored values', () => {
    window.localStorage.setItem(THEME_STORAGE_KEY, 'neon');
    render(<ThemeProvider><Probe /></ThemeProvider>);
    expect(screen.getByTestId('current-theme')).toHaveTextContent('morning');
  });
});
