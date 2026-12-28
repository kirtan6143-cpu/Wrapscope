import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
// base './' so the built site also works from GitHub Pages or a plain folder.
export default defineConfig({ plugins: [react()], base: './', build: { chunkSizeWarningLimit: 1500 } })
