/// <reference types="vite/client" />

// Eigene Build-Zeit-Variablen (Vite ersetzt import.meta.env.* beim Build).
interface ImportMetaEnv {
  // Absolute API-Basis für die native App (Capacitor). Web-Build: nicht gesetzt
  // → Fallback "/api" (same-origin).
  readonly VITE_API_BASE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
