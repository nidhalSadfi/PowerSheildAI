import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';

/** Locale-aware formatting for numbers, TND currency, percentages and dates. */
export function useFormatters() {
  const { i18n } = useTranslation();
  const locale = i18n.language.startsWith('fr') ? 'fr-TN' : 'en-US';

  return useMemo(() => {
    const number = new Intl.NumberFormat(locale, { maximumFractionDigits: 1 });
    const currency = new Intl.NumberFormat(locale, {
      style: 'currency', currency: 'TND', maximumFractionDigits: 0,
    });
    const percent = new Intl.NumberFormat(locale, {
      style: 'percent', maximumFractionDigits: 0,
    });
    const dateTime = new Intl.DateTimeFormat(locale, {
      dateStyle: 'short', timeStyle: 'medium',
    });
    const time = new Intl.DateTimeFormat(locale, { timeStyle: 'medium' });
    return {
      locale,
      formatNumber: (v: number) => number.format(v),
      formatCurrency: (v: number) => currency.format(v),
      formatPercent: (v: number) => percent.format(v),
      formatDateTime: (iso: string) => dateTime.format(new Date(iso)),
      formatTime: (iso: string) => time.format(new Date(iso)),
    };
  }, [locale]);
}
