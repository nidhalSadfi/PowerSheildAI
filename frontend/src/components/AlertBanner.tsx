import type { ReactNode } from 'react';

interface Props {
  tone: 'info' | 'warn' | 'crit';
  children: ReactNode;
}

export function AlertBanner({ tone, children }: Props) {
  return (
    <div className={`alert alert-${tone}`} role={tone === 'crit' ? 'alert' : 'status'}>
      <span aria-hidden="true">{tone === 'info' ? 'ℹ' : '⚠'}</span>
      <div>{children}</div>
    </div>
  );
}
