# Character Creator 2D — Asset-Wurzel

Statische Grafik des Character Creators. Wird unter `/character/…` ausgeliefert
(Vite-Dev wie nginx-Prod). Kanonische Anker/Metadaten: **`frontend/src/characterAssets.ts`**
(die eine Quelle, die der Renderer nutzt) + das Sidecar
`reference_character_default.json` neben der jeweiligen Grafik.

## Erwartete Dateien

| Datei | Status | Zweck |
|---|---|---|
| `reference_character_default.png` | **fehlt noch** (kommt vom Designer) | 1024×1024 RGBA — der kanonische Referenz-Render der frozen Default-Config; Ausrichtungs- und Qualitäts-Master für alle späteren Slice-Assets |
| `reference_character_default.json` | vorhanden | Metadaten: Leinwand, Anker, Version, frozen Config |

Solange die PNG fehlt, zeigt der Creator ohne Fehler den **prozeduralen
Platzhalter** (`CharacterPreview.tsx`, `onError`-Fallback).

## Leinwand & Anker (kanonisch, 1024×1024)

- `CANVAS_CENTER` (512, 512) · `HEAD_CENTER` (512, 400) · `EYE_LINE` y=452 · `MOUTH_LINE` y=560
- frontal, Kopf-und-Schultern, Kopf exakt aufrecht, mittig, Luft oben für hohe
  Frisuren/Dutt (HS16) und lange Haare. Kein Label, kein Logo, kein Rand.

Jedes spätere modulare Slice-Asset richtet sich an **exakt diesen Ankern** aus —
nie eigene Anker je Asset. Dateibenennung der Slice-Assets: siehe Manifest
(`<param_key>_<ID>.png`, Grau-Master mit `.grey`).
