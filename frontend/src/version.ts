// Die im APK gebündelte App-Version (Android-Stufe 3, In-App-Updater).
//
// Beim CI-Build aus dem Git-Tag gesetzt (VITE_APP_VERSION, z. B. bei Tag v1.3.0 →
// "1.3.0"). Ohne Tag/im Web-Build bleibt "0.0.0" — dann meldet der Updater jede
// echte Release-Version als neuer (im Web ist der Updater ohnehin aus, er läuft
// nur nativ). Der Server vergleicht numerisch und ignoriert ein führendes "v".
export const APP_VERSION = import.meta.env.VITE_APP_VERSION ?? "0.0.0";
