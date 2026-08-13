# Character Creator 2D — Asset-Wurzel

Statische Grafik des Character Creators. Wird unter `/character/…` ausgeliefert
(Vite-Dev wie nginx-Prod). Kanonische Anker/Metadaten: **`frontend/src/characterAssets.ts`**
(die eine Quelle, die der Renderer nutzt) + das Sidecar
`reference_character_default.json` neben der jeweiligen Grafik.

## Erwartete Dateien

| Datei | Status | Zweck |
|---|---|---|
| `reference_character_default.png` | **fehlt noch** (kommt vom Designer) | **Full-Body**-Default-Referenz: vollständiger Character + Rennrad (Bike VOR dem Character), frontal, freigestellt (transparente PNG) |
| `reference_character_default.json` | vorhanden | Metadaten: Präsentation, Face-Layer-Anker, Version, frozen Config |

Solange die PNG fehlt, zeigt der Creator ohne Fehler den **prozeduralen
Platzhalter** (`CharacterPreview.tsx`, `onError`-Fallback).

## Zwei getrennte Ebenen

**(A) Full-Body-Präsentation** — der sichtbare Referenz-Render (Character + Bike).
Wird mit `object-fit: contain` **vollständig** gezeigt (Kopf, Körper, beide Füße,
ganzes Rad, beide Räder, Lenker, Sattel), nie beschnitten, unverzerrt, transparent.

**(B) Modulares Identitäts-System** — Face-/Hair-Layer auf fester Leinwand
1024×1024, Anker `CANVAS_CENTER` (512, 512) · `HEAD_CENTER` (512, 400) ·
`EYE_LINE` y=452 · `MOUTH_LINE` y=560. **Bewusst erhalten** für die späteren
modularen Slice-Assets (`<param_key>_<ID>.png`, Grau-Master mit `.grey`) — nie
eigene Anker je Asset. Getrennt von der Full-Body-Referenz.

Die frozen Character-Config (17 IDs) bleibt für beide unverändert.
