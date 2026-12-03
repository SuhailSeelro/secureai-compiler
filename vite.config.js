import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Dev: the Vite server proxies /api to the FastAPI backend. Prod: FastAPI serves the built files from ./dist.
// `--mode static` builds the browser-only demo (Pyodide in a Web Worker) into ./dist-static with relative URLs.
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  base: mode === 'static' ? './' : '/',
  worker: { format: 'es' },
  server: { port: 5173, proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false } } },
  test: { environment: 'jsdom', globals: true, setupFiles: ['./src/__tests__/setup.js'], testTimeout: 30000, exclude: ['node_modules', 'dist', 'dist-static'] },
  build: { outDir: mode === 'static' ? 'dist-static' : 'dist', chunkSizeWarningLimit: 4000, sourcemap: false },
}));
