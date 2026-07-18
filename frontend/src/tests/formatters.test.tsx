import { renderHook } from '@testing-library/react';
import { beforeEach, describe, expect, it } from 'vitest';
import i18n from '../i18n';
import { useFormatters } from '../hooks/useFormatters';

beforeEach(async () => {
  await i18n.changeLanguage('en');
});

describe('locale-aware formatting', () => {
  it('formats TND currency in English', () => {
    const { result } = renderHook(() => useFormatters());
    const formatted = result.current.formatCurrency(144100);
    expect(formatted).toContain('TND');
    expect(formatted).toMatch(/144,100/);
  });

  it('formats TND currency in French with local separators', async () => {
    await i18n.changeLanguage('fr');
    const { result } = renderHook(() => useFormatters());
    const formatted = result.current.formatCurrency(144100);
    // fr-TN groups thousands with spaces (narrow no-break or regular)
    expect(formatted.replace(/[  ]/g, ' ')).toMatch(/144 100/);
  });

  it('formats percentages per locale', async () => {
    const { result: en } = renderHook(() => useFormatters());
    expect(en.current.formatPercent(0.87)).toBe('87%');

    await i18n.changeLanguage('fr');
    const { result: fr } = renderHook(() => useFormatters());
    expect(fr.current.formatPercent(0.87).replace(/[  ]/g, ' ')).toBe('87 %');
  });

  it('formats dates per locale', async () => {
    const { result } = renderHook(() => useFormatters());
    const iso = '2026-07-18T14:30:00Z';
    expect(result.current.formatDateTime(iso)).toBeTruthy();

    await i18n.changeLanguage('fr');
    const { result: fr } = renderHook(() => useFormatters());
    expect(fr.current.formatDateTime(iso)).not.toBe(result.current.formatDateTime(iso));
  });
});
