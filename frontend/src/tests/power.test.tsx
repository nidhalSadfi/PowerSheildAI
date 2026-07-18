import { render, screen, within } from '@testing-library/react';
import { beforeEach, describe, expect, it } from 'vitest';
import i18n from '../i18n';
import { GeneratorCard, GridCard } from '../components/PowerSourceCards';
import { PowerFlow } from '../components/PowerFlow';
import type { PowerAsset, PowerSource } from '../api/types';

const GRID: PowerAsset = {
  id: 'grid-main', factory_id: 'factory-1', name: 'Main Grid', asset_type: 'GRID',
  status: 'AVAILABLE', available: true, voltage_v: 400.2, frequency_hz: 50.01,
  last_event: null, last_seen_at: null, rated_power_kw: null, current_load_kw: null,
  remaining_capacity_kw: null, fuel_level_percent: null, coolant_temperature_c: null,
  oil_pressure_bar: null, battery_voltage_v: null, runtime_hours: null,
  health_score: null, maintenance_state: 'NONE', last_started_at: null,
  state_elapsed_s: 0, state_duration_s: null, stopping: false, last_failure_code: null,
};

const GENERATOR: PowerAsset = {
  ...GRID,
  id: 'generator-main', name: 'Backup Generator', asset_type: 'GENERATOR',
  status: 'RUNNING', rated_power_kw: 180, current_load_kw: 115,
  remaining_capacity_kw: 65, fuel_level_percent: 72.5, coolant_temperature_c: 78,
  oil_pressure_bar: 4.2, battery_voltage_v: 25.6, runtime_hours: 130,
  health_score: 100, voltage_v: 399.8, frequency_hz: 50.02,
};

const SOURCE: PowerSource = {
  factory_id: 'factory-1', active_source: 'GENERATOR', in_transfer: false,
  grid_available: false, generator_available: true, generator_state: 'RUNNING',
  bus_voltage_v: 399.8, bus_frequency_hz: 50.02, last_transition_at: null,
  timestamp: '2026-07-18T12:00:00Z',
};

beforeEach(async () => {
  window.localStorage.clear();
  await i18n.changeLanguage('en');
});

describe('power source cards', () => {
  it('renders grid availability, voltage and frequency', () => {
    render(<GridCard grid={GRID} />);
    const card = screen.getByTestId('grid-card');
    expect(within(card).getByText('Main Grid')).toBeInTheDocument();
    expect(within(card).getAllByText('Available').length).toBeGreaterThan(0);
    expect(within(card).getByText(/400.2 V/)).toBeInTheDocument();
    expect(within(card).getByText(/50 Hz|50.01 Hz|50\.0 Hz/)).toBeInTheDocument();
  });

  it('renders generator state, fuel, load and capacity', () => {
    render(<GeneratorCard gen={GENERATOR} />);
    const card = screen.getByTestId('generator-card');
    expect(within(card).getByText('Backup Generator')).toBeInTheDocument();
    expect(within(card).getByText('Running')).toBeInTheDocument();
    expect(within(card).getByText(/73%|72/)).toBeInTheDocument();
    expect(within(card).getByText(/115 \/ 180 kW/)).toBeInTheDocument();
    expect(within(card).getByText(/65 kW/)).toBeInTheDocument();
  });

  it('translates generator card to French', async () => {
    await i18n.changeLanguage('fr');
    render(<GeneratorCard gen={{ ...GENERATOR, status: 'STANDBY' }} />);
    const card = screen.getByTestId('generator-card');
    expect(within(card).getByText('Groupe électrogène de secours')).toBeInTheDocument();
    expect(within(card).getByText('En veille')).toBeInTheDocument();
    expect(within(card).getByText('Carburant')).toBeInTheDocument();
  });

  it('shows startup progress while starting', () => {
    render(<GeneratorCard gen={{
      ...GENERATOR, status: 'STARTING', state_elapsed_s: 6, state_duration_s: 12,
    }} />);
    expect(screen.getByText('50%')).toBeInTheDocument();
  });
});

describe('energy flow', () => {
  it('marks the generator as the active source during an outage', () => {
    render(<PowerFlow source={SOURCE} />);
    const flow = screen.getByTestId('power-flow');
    expect(within(flow).getByText('Generator power')).toBeInTheDocument();
    expect(within(flow).getByText('Unavailable')).toBeInTheDocument();  // grid
    expect(within(flow).getByText('Running')).toBeInTheDocument();      // generator
    expect(within(flow).getByText('Energized')).toBeInTheDocument();    // loads
  });

  it('shows grid as active in normal operation, in French too', async () => {
    await i18n.changeLanguage('fr');
    render(<PowerFlow source={{
      ...SOURCE, active_source: 'GRID', grid_available: true,
      generator_state: 'STANDBY',
    }} />);
    const flow = screen.getByTestId('power-flow');
    expect(within(flow).getByText('Alimentation réseau')).toBeInTheDocument();
    expect(within(flow).getByText('En veille')).toBeInTheDocument();
    expect(within(flow).getByText('Bus électrique principal')).toBeInTheDocument();
  });

  it('shows no-power state when both sources are down', () => {
    render(<PowerFlow source={{
      ...SOURCE, active_source: 'NONE', generator_available: false,
      generator_state: 'FAULT', bus_voltage_v: 0,
    }} />);
    const flow = screen.getByTestId('power-flow');
    expect(within(flow).getByText('No power source')).toBeInTheDocument();
    expect(within(flow).getByText('De-energized')).toBeInTheDocument();
  });
});
