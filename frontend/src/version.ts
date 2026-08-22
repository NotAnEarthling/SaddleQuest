// App-Version für den In-App-Updater (Android-Stufe 3).
//
// Zwei Quellen:
//  * APP_VERSION — die zur BUILD-ZEIT gebündelte Version (VITE_APP_VERSION, aus dem
//    Git-Tag). Im Web-Build "0.0.0". Fallback, wenn keine native Version vorliegt.
//  * currentAppVersion() — die tatsächliche NATIVE APK-Version (versionName) via
//    @capacitor/app. Maßgeblich in der nativen App: Weil die App ihr Frontend
//    same-origin vom Pi lädt (server.url), ist die gebündelte VITE_APP_VERSION dort
//    NICHT die APK-Version — der Updater muss die echte installierte Version fragen,
//    sonst meldete er ständig fälschlich „Update verfügbar".

import { Capacitor } from "@capacitor/core";

export const APP_VERSION = import.meta.env.VITE_APP_VERSION ?? "0.0.0";

// Liefert die installierte APK-Version (nativ) bzw. die Build-Konstante (Web).
export async function currentAppVersion(): Promise<string> {
  try {
    if (Capacitor.isNativePlatform()) {
      // Dynamisch importiert, damit der Web-Build das Plugin nicht braucht.
      const { App } = await import("@capacitor/app");
      const info = await App.getInfo();
      return info.version || APP_VERSION;
    }
  } catch {
    // Plugin fehlt/älter → Fallback auf die Build-Konstante.
  }
  return APP_VERSION;
}
