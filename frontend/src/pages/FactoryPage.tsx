import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { api } from '../api/client';
import { usePolling } from '../hooks/usePolling';
import { useMachineHealths } from '../hooks/useMachineHealths';
import { MachineStatusBadge, StatusBadge } from '../components/badges';
import { AlertBanner } from '../components/AlertBanner';
import { MetricCard } from '../components/MetricCard';
import { GeneratorCard, GridCard } from '../components/PowerSourceCards';
import { PowerFlow } from '../components/PowerFlow';
import type { Machine, MachineHealth } from '../api/types';

function MachineTable({ machines, allMachines, healths }: {
  machines: Machine[];
  allMachines: Machine[] | null;
  healths: Record<string, MachineHealth> | null;
}) {
  const { t } = useTranslation();
  const nameOf = (id: string | null) =>
    allMachines?.find((m) => m.id === id)?.name ?? id ?? '—';

  return (
    <div className="card table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">{t('common.machine')}</th>
            <th scope="col">{t('common.status')}</th>
            <th scope="col">{t('metric.health')}</th>
            <th scope="col">{t('common.priority')}</th>
            <th scope="col">{t('common.ratedPower')}</th>
            <th scope="col">{t('factoryPage.dependsOn')}</th>
            <th scope="col">{t('factoryPage.fallback')}</th>
            <th scope="col" aria-label={t('factoryPage.viewDetails')} />
          </tr>
        </thead>
        <tbody>
          {machines.map((m) => {
            const health = healths?.[m.id];
            return (
              <tr key={m.id}>
                <td>{m.name}</td>
                <td><MachineStatusBadge status={m.status} /></td>
                <td>
                  {health ? (
                    <span style={{ display: 'inline-flex', gap: '0.4rem', alignItems: 'center' }}>
                      <span className="mono">{Math.round(health.score)}</span>
                      <StatusBadge status={health.status} />
                    </span>
                  ) : '…'}
                </td>
                <td className="mono">{m.priority}</td>
                <td className="mono">{m.rated_power_kw} kW</td>
                <td>{m.depends_on_id ? nameOf(m.depends_on_id) : '—'}</td>
                <td>{m.fallback_depends_on_id ? nameOf(m.fallback_depends_on_id) : '—'}</td>
                <td>
                  <Link to={`/machines/${m.id}`}>{t('factoryPage.viewDetails')}</Link>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function FactoryPage() {
  const { t } = useTranslation();
  const { data: factories, error } = usePolling(api.factories, 30_000);
  const { data: machines } = usePolling(api.machines);
  const { data: assets } = usePolling(api.powerAssets);
  const { data: source } = usePolling(api.powerSource);
  const { data: healths } = useMachineHealths(machines?.map((m) => m.id));
  const factory = factories?.[0];

  if (error && !factory) {
    return <AlertBanner tone="crit">{t('common.apiUnreachable')}</AlertBanner>;
  }

  const grid = assets?.find((a) => a.asset_type === 'GRID');
  const generator = assets?.find((a) => a.asset_type === 'GENERATOR');
  const essential = machines?.filter((m) => m.essential) ?? [];
  const operational = machines?.filter((m) => !m.essential) ?? [];

  return (
    <div className="stack">
      <h1>{t('factoryPage.title')}</h1>

      {factory && (
        <div className="grid grid-metrics">
          <MetricCard label={t('common.machines')} value={machines?.length ?? '…'} />
          <MetricCard
            label={t('factoryPage.nominalVoltage')}
            value={`${factory.nominal_voltage_v} V`}
          />
          <MetricCard
            label={t('factoryPage.generatorCapacity')}
            value={`${factory.generator_capacity_kw} kW`}
          />
        </div>
      )}

      <section aria-label={t('powerAssets.powerSources')}>
        <h2>{t('powerAssets.powerSources')}</h2>
        <div className="grid grid-2">
          {grid && <GridCard grid={grid} />}
          {generator && <GeneratorCard gen={generator} />}
        </div>
      </section>

      {source && <PowerFlow source={source} />}

      <section aria-label={t('powerAssets.criticalInfrastructure')}>
        <h2>{t('powerAssets.criticalInfrastructure')}</h2>
        <MachineTable machines={essential} allMachines={machines} healths={healths} />
      </section>

      <section aria-label={t('powerAssets.operationalLoads')}>
        <h2>{t('powerAssets.operationalLoads')}</h2>
        <MachineTable machines={operational} allMachines={machines} healths={healths} />
      </section>
    </div>
  );
}
