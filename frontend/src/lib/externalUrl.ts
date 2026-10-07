// Download-Links der nativen App (APK-Update, GPX-Export) müssen im SYSTEM-Browser
// landen — der App-Webview kann keine Dateien speichern.
//
// Capacitor reicht einen Link nur dann an den System-Browser weiter, wenn er auf
// einen ANDEREN Host zeigt als die App selbst; window.open(…, "_system") ist ein
// Cordova-Begriff, den Capacitor ignoriert. Seit die App ihr Frontend vom Server
// lädt (capacitor server.url, same-origin fürs Login), läge ein relativer
// /api-Link auf demselben Host → er bliebe im Webview → es passiert gar nichts.
//
// Darum zeigen diese Links auf eine öffentliche HTTPS-Basis, deren Host sich vom
// aktuellen unterscheidet. Beide Hosts landen im selben nginx und Backend, die
// kurzlebigen Download-Tokens gelten also auf beiden.

/** Öffentliche API-Basen, in Wunschreihenfolge (Cloudflare Tunnel → Pi). */
export const PUBLIC_API_BASES = [
  "https://saddlequest.de/api",
  "https://www.saddlequest.de/api",
] as const;

/** Erste öffentliche API-Basis, deren Host NICHT `currentHost` ist. */
export function externalApiBase(currentHost: string): string {
  const host = currentHost.trim().toLowerCase();
  for (const base of PUBLIC_API_BASES) {
    if (new URL(base).hostname !== host) return base;
  }
  return PUBLIC_API_BASES[0];
}

/** Absolute URL für einen Download, der im System-Browser öffnen soll. */
export function externalDownloadUrl(path: string, token: string): string {
  const host = typeof window !== "undefined" ? window.location.hostname : "";
  return `${externalApiBase(host)}${path}?t=${encodeURIComponent(token)}`;
}
