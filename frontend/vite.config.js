import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
  ],
  test: {
    environment: 'jsdom',
    globals: true,
    exclude: ['**/node_modules/**', '**/dist/**', 'e2e/**'],
  },
  optimizeDeps: {
    // Libraries loaded with import() only when needed. Pre-bundle them when the
    // dev server starts; otherwise Vite discovers them mid-session, re-bundles,
    // and the open page fails with "504 Outdated Optimize Dep" (a blank page).
    include: ['exifr'],
  },
  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            {
              name: 'react-vendor',
              test: /node_modules[\\/](react|react-dom|react-router-dom)[\\/]/,
            },
            {
              name: 'motion-vendor',
              test: /node_modules[\\/](framer-motion|gsap|lenis)[\\/]/,
            },
            {
              name: 'map-vendor',
              test: /node_modules[\\/](leaflet|react-leaflet)[\\/]/,
            },
          ],
        },
      },
    },
  },
})
