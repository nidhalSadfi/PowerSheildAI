import { api } from '../api/client';
import type { MachineHealth } from '../api/types';
import { usePolling, type PollState } from './usePolling';

/** Health for every machine in one poll cycle (5 s — heavier than telemetry). */
export function useMachineHealths(machineIds: string[] | undefined): PollState<Record<string, MachineHealth>> {
  const key = machineIds?.join(',') ?? '';
  return usePolling(
    async () => {
      if (!key) return {};
      const healths = await Promise.all(key.split(',').map((id) => api.machineHealth(id)));
      return Object.fromEntries(healths.map((h) => [h.machine_id, h]));
    },
    5000,
    key.length > 0,
  );
}
