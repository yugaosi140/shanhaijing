import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes('node_modules/react') || id.includes('node_modules/react-dom')) {
            return 'vendor-react';
          }
          if (id.includes('/src/data/') || id.includes('\\src\\data\\')) {
            return 'game-data';
          }
          if (id.includes('/src/canvas/') || id.includes('\\src\\canvas\\')) {
            return 'game-canvas';
          }
          if (id.includes('/src/audio/') || id.includes('\\src\\audio\\')) {
            return 'game-audio';
          }
          if (id.includes('/src/strategy/') || id.includes('\\src\\strategy\\')) {
            return 'game-strategy';
          }
          return undefined;
        },
      },
    },
  },
});
