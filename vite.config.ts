import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    host: '0.0.0.0',
    proxy: {
      '/api/python': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/home': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/search': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/anime': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/episodes': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/stream': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/genres': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/api/proxy': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      }
    }
  }
});
