import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import type { PowerAsset, PowerSource } from '../api/types';
import { Badge } from './badges';
import { useFormatters } from '../hooks/useFormatters';

type Tone = 'ok' | 'warn' | 'crit' | 'info' | 'neutral';

const GEN_STATE_TONES: Record<string, Tone> = {
  OFF: 'neutral', STANDBY: 'info', STARTING: 'warn', STABILIZING: 'warn',
  RUNNING: 'ok', OVERLOADED: 'crit', FAULT: 'crit', MAINTENANCE: 'warn',
  UNAVAILABLE: 'crit',
};

export function GeneratorStateBadge({ state }: { state: string }) {
  const { t } = useTranslation();
  return <Badge tone={GEN_STATE_TONES[state] ?? 'neutral'} label={t(`genState.${state}`, state)} />;
}

function Row({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="rec-head">
      <span className="muted small">{label}</span>
      <span className="mono small">{value}</span>
    </div>
  );
}

export function GridCard({ grid }: { grid: PowerAsset }) {
  const { t } = useTranslation();
  const { formatNumber } = useFormatters();
  return (
    <div className="card stack" style={{ gap: '0.45rem' }} data-testid="grid-card">
      <div className="rec-head">
        <h3 style={{ margin: 0 }}>{t('powerAssets.mainGrid')}</h3>
        <Badge
          tone={grid.available ? 'ok' : 'crit'}
          label={grid.available ? t('powerAssets.available') : t('powerAssets.unavailable')}
        />
      </div>
      <Row label={t('metric.voltage')}
        value={grid.voltage_v != null ? `${formatNumber(grid.voltage_v)} V` : '—'} />
      <Row label={t('powerAssets.frequency')}
        value={grid.frequency_hz != null ? `${formatNumber(grid.frequency_hz)} Hz` : '—'} />
      <Row label={t('common.status')} value={t(`gridStatus.${grid.status}`, grid.status)} />
      <Row label={t('powerAssets.lastEvent')}
        value={grid.last_event ? t(`power.${grid.last_event}`, grid.last_event) : t('common.none')} />
    </div>
  );
}

export function GeneratorCard({ gen }: { gen: PowerAsset }) {
  const { t } = useTranslation();
  const { formatNumber, formatPercent } = useFormatters();
  const startupProgress = gen.state_duration_s
    ? Math.min(1, gen.state_elapsed_s / gen.state_duration_s)
    : null;

  return (
    <div className="card stack" style={{ gap: '0.45rem' }} data-testid="generator-card">
      <div className="rec-head">
        <h3 style={{ margin: 0 }}>{t('powerAssets.backupGenerator')}</h3>
        <GeneratorStateBadge state={gen.status} />
      </div>
      {startupProgress != null && (gen.status === 'STARTING' || gen.status === 'STABILIZING') && (
        <div className="gauge" aria-label={t('powerAssets.startupProgress')}>
          <div className="gauge-bar">
            <div className="gauge-fill warn" style={{ width: `${startupProgress * 100}%` }} />
          </div>
          <span className="gauge-value mono small">{Math.round(startupProgress * 100)}%</span>
        </div>
      )}
      <Row label={t('metric.health')}
        value={gen.health_score != null ? formatNumber(gen.health_score) : '—'} />
      <Row label={t('powerAssets.fuel')}
        value={gen.fuel_level_percent != null
          ? formatPercent(gen.fuel_level_percent / 100) : '—'} />
      <Row label={t('powerAssets.load')}
        value={`${formatNumber(gen.current_load_kw ?? 0)} / ${formatNumber(gen.rated_power_kw ?? 0)} kW`} />
      <Row label={t('recovery.remainingCapacity')}
        value={gen.remaining_capacity_kw != null
          ? `${formatNumber(gen.remaining_capacity_kw)} kW` : '—'} />
      <Row label={t('metric.voltage')}
        value={gen.voltage_v != null ? `${formatNumber(gen.voltage_v)} V` : '—'} />
      <Row label={t('powerAssets.frequency')}
        value={gen.frequency_hz != null ? `${formatNumber(gen.frequency_hz)} Hz` : '—'} />
      <Row label={t('powerAssets.maintenance')}
        value={t(`maintenance.${gen.maintenance_state}`, gen.maintenance_state)} />
    </div>
  );
}

export function ActiveSourceBadge({ source }: { source: PowerSource }) {
  const { t } = useTranslation();
  const tone: Tone = source.active_source === 'GRID' ? 'ok'
    : source.active_source === 'GENERATOR' ? 'info'
      : source.active_source === 'NONE' ? 'crit' : 'warn';
  return <Badge tone={tone} label={t(`powerSource.${source.active_source}`)} />;
}
