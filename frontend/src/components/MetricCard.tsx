import type { ReactNode } from 'react';

interface Props {
  label: string;
  value: ReactNode;
  sub?: ReactNode;
}

export function MetricCard({ label, value, sub }: Props) {
  return (
    <div className="card metric-card">
      <div className="metric-label">{label}</div>
      <div className="metric-value mono">{value}</div>
      {sub != null && <div className="metric-sub">{sub}</div>}
    </div>
  );
}
