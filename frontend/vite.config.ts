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
  build: {
    rollupOptions: {
      output: {
        // Vendor-Splitting: Bibliotheken ändern sich fast nie, unser Code täglich.
        // Getrennte Chunks bekommen einen eigenen Content-Hash im Dateinamen — ein
        // Deploy, der nur App-Code ändert, invalidiert sie NICHT, sie bleiben im
        // Browser-Cache liegen. Das zahlt sich beim 2-Minuten-Autodeploy aus.
        // Leaflet ist der dickste Brocken und steckt nur in der Karten-Seite —
        // eigener Chunk, damit er den Rest nicht aufbläht.
        manualChunks(id) {
          if (!id.includes("node_modules")) return undefined;
          // MapLibre GL (Vektor-3D-Karte) ist der dickste Brocken und steckt nur
          // in der Home-Karte — eigener Chunk, damit er den Rest nicht aufbläht.
          if (id.includes("maplibre-gl")) return "maplibre";
          if (id.includes("leaflet")) return "leaflet";
          if (/[\\/]node_modules[\\/](react|react-dom|react-router|react-router-dom|scheduler)[\\/]/.test(id)) {
            return "react-vendor";
          }
          // Sonst (aktuell nichts weiter) im Haupt-Chunk lassen — kein leerer
          // „vendor"-Chunk. Käme später eine dicke Lib dazu, bekäme sie hier
          // ihren eigenen Eintrag.
          return undefined;
        },
      },
    },
  },
});
