import type { CapacitorConfig } from "@capacitor/cli";

// Die Web-Assets (gebautes frontend/dist) werden vor dem Build nach mobile/www
// kopiert; Capacitor bündelt sie in die App. Das Frontend spricht die API absolut
// an (VITE_API_BASE beim Frontend-Build auf die Pi-URL setzen).
const config: CapacitorConfig = {
  appId: "net.saddlequest.app",
  appName: "Saddlequest",
  webDir: "www",
  server: { androidScheme: "https" },
};

export default config;
