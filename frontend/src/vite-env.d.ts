/// <reference types="vite/client" />

// Eigene Build-Zeit-Variablen (Vite ersetzt import.meta.env.* beim Build).
interface ImportMetaEnv {
  // Absolute API-Basis für die native App (Capacitor). Web-Build: nicht gesetzt
  // → Fallback "/api" (same-origin).
  readonly VITE_API_BASE?: string;
  // Im APK gebündelte App-Version (aus dem Git-Tag beim CI-Build). Ohne Tag
  // → Fallback "0.0.0". Grundlage des In-App-Updaters (version.ts).
  readonly VITE_APP_VERSION?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
