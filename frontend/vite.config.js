import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Dev: the Vite server proxies /api to the FastAPI backend. Prod: FastAPI serves the built files from ./dist.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false } } },
  test: { environment: 'jsdom', globals: true, setupFiles: ['./src/__tests__/setup.js'], testTimeout: 30000 },
  build: { outDir: 'dist', chunkSizeWarningLimit: 4000, sourcemap: false },
});
