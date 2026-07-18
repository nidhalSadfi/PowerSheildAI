/// <reference types="vitest" />
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [react()],
  server: {
    host: true, // listen on all interfaces so other devices on the LAN can connect
    port: 5173,
    proxy: {
      // 127.0.0.1 (not localhost): Node 18 resolves localhost to ::1 first,
      // while uvicorn binds IPv4 only.
      '/api': 'http://127.0.0.1:8000',
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['src/tests/setup.ts'],
    css: false,
  },
});
