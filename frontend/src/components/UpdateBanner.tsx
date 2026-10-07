// In-App-Updater-Banner (Android-Stufe 3).
//
// Läuft NUR in der nativen App (isNative). Beim ersten Rendern fragt er den Pi, ob
// es eine neuere App-Version gibt; wenn ja, erscheint ein dezentes Band mit
// „Installieren". Der Download läuft über den Pi (der holt die APK mit Token von
// GitHub) und wird im SYSTEM-Browser geöffnet — Android lädt die Datei und bietet
// die Installation an (einmalig „Installieren aus unbekannten Quellen" erlauben).
//
// Im Web rendert die Komponente nichts (dort gibt es keine App zu aktualisieren,
// und der Server meldet ohnehin „nicht verfügbar").

import { useEffect, useState } from "react";
import { getAppUpdate, appDownloadUrl } from "../api";
import type { AppUpdate } from "../api";
import { isNative } from "../lib/geo";
import { currentAppVersion } from "../version";

// Merkt sich für die laufende Sitzung, dass der Nutzer das Band weggeklickt hat —
// sonst käme es bei jedem Seitenwechsel zurück.
const DISMISS_KEY = "sq_update_dismissed_v1";

export default function UpdateBanner() {
  const [update, setUpdate] = useState<AppUpdate | null>(null);
  const [dismissed, setDismissed] = useState(false);

  useEffect(() => {
    if (!isNative()) return; // nur native App
    let cancelled = false;
    // Die tatsächlich installierte APK-Version fragen (nicht die gebündelte
    // Build-Konstante — die App lädt das Frontend same-origin vom Pi).
    currentAppVersion()
      .then((version) => getAppUpdate(version))
      .then((u) => {
        if (cancelled) return;
        // Nicht erneut zeigen, wenn genau diese Version schon weggeklickt wurde.
        try {
          if (u.available && sessionStorage.getItem(DISMISS_KEY) === u.latest) {
            setDismissed(true);
          }
        } catch {
          // sessionStorage nicht verfügbar — dann eben immer zeigen.
        }
        setUpdate(u);
      })
      .catch(() => {
        // Update-Prüfung ist Kür: scheitert sie (offline, Server aus), still nichts.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!update || !update.available || !update.token || dismissed) return null;

  const install = () => {
    const url = appDownloadUrl(update.token as string);
    // Die URL liegt auf einem anderen Host als die App → Capacitor öffnet sie im
    // System-Browser (nicht im App-Webview, der keine Downloads speichern kann);
    // der lädt die APK und ruft den Installer auf. Siehe lib/externalUrl.ts.
    window.open(url, "_system");
  };

  const dismiss = () => {
    try {
      if (update.latest) sessionStorage.setItem(DISMISS_KEY, update.latest);
    } catch {
      // egal — dann bleibt es nur für dieses Rendern weg.
    }
    setDismissed(true);
  };

  return (
    <div className="sq-update-banner" role="status">
      <span className="sq-update-text">
        🚀 Neue Version <strong>{update.latest}</strong> verfügbar
      </span>
      <span className="sq-update-actions">
        <button type="button" className="btn btn-primary" onClick={install}>
          Installieren
        </button>
        <button type="button" className="btn btn-ghost" onClick={dismiss} aria-label="Später">
          Später
        </button>
      </span>
    </div>
  );
}
