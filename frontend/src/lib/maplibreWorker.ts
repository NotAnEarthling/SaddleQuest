// MapLibre ab v6 wird nur noch als ESM ausgeliefert und lädt seinen Web-Worker
// zur Laufzeit als eigene Datei (`maplibre-gl-worker.mjs`) — relativ zu seiner
// eigenen Modul-URL, über einen dynamisch zusammengesetzten Pfad. Den erkennt
// Vite beim Bündeln NICHT: Die Worker-Datei landete sonst gar nicht in dist/,
// die Karte bliebe leer (Kacheln werden im Worker verarbeitet).
//
// `?url` lässt Vite die Datei als Asset mit Hash ausgeben und liefert deren URL;
// setWorkerUrl() sagt MapLibre, wo sie liegt. Same-Origin → passt zur CSP
// (`worker-src 'self' blob:`, frontend/nginx-security-headers.inc).
//
// Als Seiteneffekt-Modul VOR jedem `new maplibregl.Map(...)` importieren.
import * as maplibregl from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";

maplibregl.setWorkerUrl(workerUrl);
