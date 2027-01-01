import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({
  plugins: [react()],
  base: '/factory/exchange/',
  build: {
    sourcemap: false,
    // The content policy allows fonts from this server only, no data: URLs.
    assetsInlineLimit: 0,
    rollupOptions: { output: { manualChunks: (id) => /node_modules\/(react|react-dom|scheduler|@mantine|@floating-ui)\//.test(id) ? 'vendor' : undefined } },
  },
  server: { proxy: { '/factory/exchange-snapshot': 'http://127.0.0.1:9089' } },
});
