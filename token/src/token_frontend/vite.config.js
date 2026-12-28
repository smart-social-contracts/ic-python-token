import { fileURLToPath, URL } from 'url';
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite';
import dotenv from 'dotenv';
import { execSync } from 'child_process';

dotenv.config({ path: '../../.env' });

let commitHash = 'unknown';
try {
  commitHash = execSync('git rev-parse --short HEAD').toString().trim();
} catch (e) {
  // Git command may fail in Docker or CI environments
  console.warn('Could not get git commit hash:', e.message);
}
const buildTime = new Date().toISOString();
const version = process.env.npm_package_version || '0.1.0';

export default defineConfig({
  define: {
    __APP_VERSION__: JSON.stringify(version),
    __COMMIT_HASH__: JSON.stringify(commitHash),
    __BUILD_TIME__: JSON.stringify(buildTime),
    __TOKEN_BACKEND__: JSON.stringify(process.env.CANISTER_ID_TOKEN_BACKEND || ''),
  },
  build: {
    emptyOutDir: true,
  },
  optimizeDeps: {
    esbuildOptions: {
      define: {
        global: "globalThis",
      },
    },
  },
  server: {
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  plugins: [sveltekit()],
  test: {
    environment: 'jsdom',
    include: ['tests/unit/**/*.test.js'],
    coverage: { include: ['src/lib/**'], thresholds: { lines: 95, statements: 95, functions: 95 } },
  },
  resolve: {
    alias: [
      {
        find: "declarations",
        replacement: fileURLToPath(
          new URL("../declarations", import.meta.url)
        ),
      },
    ],
    ...(process.env.VITEST ? { conditions: ['browser'] } : {}),
  },
});
