import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  // rollup native .node 被 Windows AppControl 拦截时
  // 用纯 JS 兜底（降低 build 性能但能跑）
  optimizeDeps: {
    esbuildOptions: {
      target: 'es2020',
    },
  },
})
