import type { CSSProperties } from 'react';
import { useTranslation } from 'react-i18next';
import type { PowerSource } from '../api/types';
import { GeneratorStateBadge } from './PowerSourceCards';
import { Badge } from './badges';

/** Simple responsive energy-flow diagram (pure CSS, theme-aware):
 *
 *   Grid ────┐
 *            ├── Main Bus ── Factory Loads
 *   Generator┘
 */
export function PowerFlow({ source }: { source: PowerSource }) {
  const { t } = useTranslation();
  const gridActive = source.active_source === 'GRID' || source.active_source === 'TRANSFER_TO_GRID';
  const genActive = source.active_source === 'GENERATOR'
    || source.active_source === 'TRANSFER_TO_GENERATOR';
  const busEnergized = gridActive || genActive;

  const node = (active: boolean, faulted = false): CSSProperties => ({
    border: `2px solid ${faulted ? 'var(--crit)' : active ? 'var(--accent)' : 'var(--border)'}`,
    background: active ? 'var(--info-bg)' : 'var(--card)',
    color: faulted ? 'var(--crit)' : 'var(--text)',
    opacity: active || faulted ? 1 : 0.65,
    borderRadius: 8,
    padding: '0.5rem 0.75rem',
    minWidth: '7.5rem',
    textAlign: 'center',
  });
  const wire = (active: boolean): CSSProperties => ({
    flex: '1 1 1.2rem',
    minWidth: '1.2rem',
    height: 0,
    borderTop: `3px ${active ? 'solid var(--accent)' : 'dashed var(--border)'}`,
    alignSelf: 'center',
  });

  return (
    <div className="card" data-testid="power-flow" role="img"
      aria-label={`${t('powerAssets.energyFlow')} — ${t(`powerSource.${source.active_source}`)}`}>
      <div className="rec-head">
        <h3 style={{ margin: 0 }}>{t('powerAssets.energyFlow')}</h3>
        <Badge
          tone={source.active_source === 'GRID' ? 'ok'
            : source.active_source === 'GENERATOR' ? 'info'
              : source.active_source === 'NONE' ? 'crit' : 'warn'}
          label={t(`powerSource.${source.active_source}`)}
        />
      </div>
      <div style={{
        display: 'flex', alignItems: 'stretch', gap: '0.25rem',
        flexWrap: 'wrap', marginTop: '0.75rem',
      }}>
        <div className="stack" style={{ gap: '0.5rem', justifyContent: 'center' }}>
          <div style={node(gridActive, !source.grid_available)}>
            <div>{t('powerAssets.mainGrid')}</div>
            <span className="small muted">
              {source.grid_available ? t('powerAssets.available') : t('powerAssets.unavailable')}
            </span>
          </div>
          <div style={node(genActive, !source.generator_available)}>
            <div>{t('powerAssets.backupGenerator')}</div>
            <GeneratorStateBadge state={source.generator_state} />
          </div>
        </div>
        <div style={wire(busEnergized)} aria-hidden="true" />
        <div style={{ ...node(busEnergized), alignSelf: 'center' }}>
          <div>{t('powerAssets.mainBus')}</div>
          <span className="small muted mono">
            {source.bus_voltage_v != null ? `${Math.round(source.bus_voltage_v)} V` : '—'}
            {source.bus_frequency_hz ? ` · ${source.bus_frequency_hz.toFixed(1)} Hz` : ''}
          </span>
        </div>
        <div style={wire(busEnergized)} aria-hidden="true" />
        <div style={{ ...node(busEnergized), alignSelf: 'center' }}>
          <div>{t('powerAssets.factoryLoads')}</div>
          <span className="small muted">
            {busEnergized ? t('powerAssets.energized') : t('powerAssets.deEnergized')}
          </span>
        </div>
      </div>
    </div>
  );
}
