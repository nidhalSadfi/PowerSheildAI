import '@testing-library/jest-dom';
import { vi } from 'vitest';

// jsdom has no ResizeObserver (Recharts needs it)
class ResizeObserverMock {
  observe() {}
  unobserve() {}
  disconnect() {}
}
vi.stubGlobal('ResizeObserver', ResizeObserverMock);

// Default fetch mock: every API call resolves to an empty payload so
// components render without a live backend.
vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
  const url = String(input);
  const listEndpoints = ['/factories', '/machines', '/recommendations', '/power/events'];
  const body = listEndpoints.some((e) => url.endsWith(e)) ? [] : {};
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  });
}));
