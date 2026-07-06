import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev-Proxy: /api/* -> FastAPI (läuft in WSL auf :8000). Spart CORS-Konfiguration.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
