import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
// Dev mode stands in for Nginx: each API prefix goes to its service.
const ports = { users: 8001, events: 8002, tickets: 8003, payments: 8004, checkin: 8005, reports: 8006 }
export default defineConfig({ plugins: [react()], server: { proxy: Object.fromEntries(
  Object.entries(ports).map(([n, p]) => [`/api/${n}/`, { target: `http://localhost:${p}`, changeOrigin: true }])) } })
