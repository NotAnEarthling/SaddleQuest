# Charakter & Kosmetik — Design-Doc

> Ergänzt PROJECT.md (v. a. §11 Belohnungssystem, §18 Spiegel-Figur). Bei Konflikt
> gilt PROJECT.md. Dieses Doc zurrt Fahrer-/Rad-Aussehen, Editor, Währung und
> Bau-Reihenfolge fest. Stand: festgezurrt mit dem Product-Owner.

## 0. Grundgesetz (aus §11, nicht verhandelbar)

Zwei Ökonomien, die sich **nie** berühren:

1. **Verdienst** (Charakter-Level, Form-Stufe, Ligen, Skill-Trees) — *unkäuflich*,
   ausschließlich durch echtes Fahren. Integritätskern.
2. **Ausdruck** (Aussehen, Rad-Lack, Titel, Rahmen, Abzeichen) — erspielbar **und**
   später kaufbar, aber **nie ein Vorteil**.

**Merksatz: Geld kauft Ausdruck, niemals Vorteil.**
Und: **keine Zufalls-Truhen für Echtgeld** (DE/EU-Recht, Jugendschutz) — nur
bekannte, direkt sichtbare Kosmetik.

## 1. Verdiente vs. gewählte Kanäle (die harte Trennung)

Heute trägt die Spiegel-Figur alles Verdiente in genau den Kanälen, die künftig
frei wählbar sein sollen. Wenn das Trikot wählbar wird, kann es nicht länger die
Form-Stufe kodieren. Deshalb: Kanäle sauber trennen.

| Signal | Quelle | heute | künftig |
|---|---|---|---|
| Form-Stufe | verdient | Trikot-**Farbe** | **verdientes Rang-Emblem** (Abzeichen/Nummernschild an der Figur) + Level-Ring |
| Level | verdient | Größe | bleibt Größe/Ring |
| Mana | verdient | Aura | bleibt Aura |
| Skills | verdient | Kulisse | bleibt Kulisse |
| Trikot, Helm, Brille, Haare, … | **gewählt** | — | frei gewählt (Ausdruck) |

So bleibt das Spiegel-Prinzip (§18 „alles Verdiente ist sichtbar") wahr — nur auf
eigenen Kanälen statt auf der Kleidung.

## 2. Die neue Pose

Fahrer steht **frontal, Blick nach vorne**, und hält das Rad **vor sich** (eine Hand
am Sattel, eine am Lenker); das Rad im Seitenprofil davor, **dominant** (fast bild-
breit, vom Boden bis Hüfthöhe). Trennt Fahrer (Aussehen) und Rad (Typ/Lack) sauber
— beide unabhängig. Rang-Emblem, Aura und Skill-Kulisse bleiben drumherum.

Umsetzung als **modularer Vektor**: pro Slot ein SVG-Teil mit fester Layer-
Reihenfolge (z-Index) und Schattierung (Verläufe/Glanz). Später kann ein einzelnes
Teil (oder alles) durch reichere Illustration ersetzt werden — **ohne Datenmodell-
Änderung**: Slots bleiben, nur die Grafik pro Item wird hübscher.

> **Der finale Look kommt von einem Grafiker/Designer (oder Bild-Generator).** Die
> aktuellen SVGs sind bewusst funktionale Platzhalter. Der modulare Slot-Aufbau ist
> genau dafür da: je Slot ein **SVG-Teil oder eine (Raster-)Bild-Ebene** — das
> Datenmodell bleibt unberührt. Details zur Raster-Produktion in §3.

> **Rahmen-Hinweis (Layout):** Die stehende Figur ist hoch **und** breit und passt
> **nicht** in den runden, beschnittenen Level-Ring (`sq-mirror-ring`, `overflow:
> hidden`), in dem die alte Fahr-Figur sitzt. Sie braucht einen eigenen Rahmen
> (Hochformat-Medaillon statt Roundel). Der Level-Ring/-Zähler kann daneben/darunter
> weiterleben. Diese Layout-Frage gehört mit zum Design-Schritt.

## 3. Anpassbare Teile

### Grund-Figur: männlich / weiblich
Zwei Basis-Silhouetten (Schulter-/Taille-/Hüft-Verhältnis, Standard-Haar). **Startwert
aus dem vorhandenen `user.sex`** (ist fürs W/kg-Modell §6 ohnehin da) — kein neues
Pflichtfeld. Später ein **rein kosmetischer** Umschalter, falls jemand die Darstellung
abweichend vom physiologischen `sex` will (die Einstufung bleibt an `sex`, die Figur
darf abweichen — Ausdruck, nie Vorteil).

### Slot-Katalog (kanonisch)
Jeder Slot ist eine unabhängige Ebene mit optionaler Farbe (`tint`). „im Code" =
Slot existiert (Katalog + Editor + Figur), „scaffold" = Slot + Default vorhanden,
Varianten kommen mit der Designer-Grafik.

| Slot | Inhalt | Farbe | „keiner" | Status |
|---|---|---|---|---|
| `figure_base` | Basiskörper (m/w; später neutral-athletisch) | — | — | im Code |
| `skin` | Hautton | ✅ | — | im Code |
| `hair` | Frisur | ✅ | — | im Code |
| `brows` | Augenbrauen (Form) | ✅ eigene | — | im Code |
| `eyes` | Augen (Farbe; Form später) | ✅ | — | im Code |
| `nose` / `mouth` / `ears` | Gesichtsformen | — | — | scaffold |
| `beard` | Bart | ✅ | ✅ | im Code |
| `helmet` | Helm (Modelle) | ✅ | ✅ | im Code |
| `glasses` | Brille (Modelle) | — | ✅ | im Code |
| `top` | Oberteil: Trikot/Shirt/T-Shirt | ✅ | — | im Code (scaffold) |
| `bottom` | Unterteil: Bib/kurz/lang/Sporthose | ✅ | — | im Code (scaffold) |
| `shoes` | Schuhe: Sneaker/Klick/BOA | ✅ | — | im Code (scaffold) |
| — Rad — | folgt dem aktiven **Stall-Rad** (kein Slot) | (Lack später) | — | Stall §13 |

**Farbpalette gemeinsam, Auswahl unabhängig:** Haar-, Brauen-, Bartfarbe teilen sich
eine Palette, sind aber je Slot frei wählbar (eigener `tint`). Master-Kleidung:
**neutrales Grau** → `tint` legt die Farbe drauf.

### Kunst-Richtung (Design-Brief)
- **Figur:** erwachsen (~28–34), athletisch, nicht übertrainiert, realistische Anatomie,
  leicht idealisierte Proportionen (etwas längere Beine, etwas breitere Schultern,
  neutrale Hüfte). Gesicht oval, dezenter Kiefer/Wangenknochen, weiche Nase, sehr
  leichtes Lächeln über die Mundwinkel. Mehrere Hauttöne.
- **Pose:** frontal, Blick direkt zur Kamera, Kopf exakt gerade, selbstbewusst, leicht
  breitbeiniger Stand, Knie locker; **Rad vollständig vor dem Charakter**, eine Hand am
  Lenker, eine am Sattel. **Seite spiegelbar** (späterer kosmetischer Toggle).
- **Kamera:** Augenhöhe, Mittelachse, neutraler Brennweiten-Look, **Ganzkörper inkl.
  Schuhe**, Luft um die Figur.
- **Licht:** Hauptlicht weich von oben-links, modellierend; weiche Schatten, dezentes
  Rim Light, dezenter Bodenschatten.
- **Stil:** 2D-Illustration mit hochwertigem 3D-Render-Look; realistische Materialien,
  leicht geglättete Haut, vereinfachte realistische Haare/Stoffe; **Rad etwas
  realistischer als der Charakter**; clean, hochwertig, sportlich, zeitlos.

### Produktion mit einem Bild-Generator (z. B. ChatGPT) — der Knackpunkt
Ein Bildgenerator liefert **ganze Kompositionen, keine getrennten Ebenen**. Für das
modulare Mischen (jeder Helm × jedes Oberteil × jede Frisur …) braucht es **je Slot
eine EINZELNE, transparente Ebene auf gemeinsamem Raster** — gleiche Kamera, Pose,
Größe und **Ankerpunkte** (Kopf-Mitte, Griffpunkte Lenker/Sattel). Sonst passen die
Teile nicht übereinander.
- **Einfärbbare Slots als neutral-graue Master** exportieren (Haut, Haare, Oberteil,
  Unterteil, Schuhe, Bart, Brauen) — die App legt die Farbe per `tint` drauf.
- **Datenmodell trägt Raster wie SVG:** Slot-Grafik = SVG-Pfad **oder** Bild-Ebene
  (PNG/Data-URI). Nichts am Modell ändert sich, nur die Grafik pro Item.
- **Empfehlung:** feste Canvas-Größe + Anker definieren, dann jeden Slot einzeln
  generieren/freistellen (transparenter Hintergrund).

### Rad-Typen (Stall §13, kein Kosmetik-Slot)
Master: **Gravelbike** (neutral dunkel, keine Marken/Logos, realistische Geometrie).
Später: Rennrad · Gravel · City · E-Bike · MTB · Fixie · Trekking/Touren. Neue Typen =
neue `BikeType` im Stall, kein Aussehen-Slot.

### Rad-Baukasten 3D (festgezurrt mit dem Product-Owner, 01.10.2026)
Der 3D-Karten-Avatar fährt ein Rad aus einem **Baukasten**: Quelle ist
`art/3d/bike_gravel.py` (Blender-Skript, reproduzierbar), Ausgabe ein glTF, in dem
**alle** Varianten liegen (`SQ_V_<slot>_<variante>`); die App blendet je Slot genau
eine ein. Griff-Ankerpunkte hängen an der Lenker-Variante (die Hände folgen dem Lenker).

- **Rahmen = Stall-Radtyp, kein Kosmetik-Slot.** Der Radtyp bestimmt die Physik (CdA,
  `core/constants.py`), also zeigt die Figur die Rahmen-Familie des echten Rads.
  Familien: Gravel · Rennrad · MTB Hardtail (alle drei gebaut, `FAMILIES` in
  `bike_gravel.py`, GLBs `bike/<familie>.glb`) · City/Trekking · Fixie/Singlespeed.
  Eine Familie = Geometrietabelle (Stack/Reach, Winkel, Kettenstreben, Radstand, Reifen)
  + Antrieb (Blätter/Kassette) + Gabeltyp (starr/Federgabel) + Standard-Ausstattung;
  alles andere baut derselbe Code. Rennrad/MTB sind noch nicht in der App: dafür fehlen
  die je Familie gebackenen Fahr-/Steh-Posen (andere Sattel-/Griffpunkte) und die
  Raddrehung (Radius je Familie statt fest 0,35 m in `avatar3dLoader.ts`).
- **Oberflächen** (25.12.2026): Normal-Maps aus Code (Carbon, Lenkerband, Reifenprofil,
  Sattel) über UVs in Metern, dazu gebackene AO als Vertex-Farbe (COLOR_0, three.js
  multipliziert sie auf die Grundfarbe). Dazu Rauheits-Karten (glTF metallicRoughnessTexture, nur G = Rauheit): Lack, Carbon,
  Metall (gebürstet), Gummi, Reifen, Leder glänzen ungleichmäßig um ihren Grundwert. Kein
  Laufzeit-Aufwand; GLB je Rad ≈ 2,8 MB roh, ≈ 1,2 MB gepackt.
  **City/Trekking und Fixie gibt es als `BikeType` noch nicht** — sie brauchen einen
  neuen Typ samt Physik-Werten (CdA/Position), bevor der Stall sie anbieten kann.
- **Kompression** (25.12.2026): Alle GLBs sind mit meshoptimizer gepackt (`npm run pack-models`
  in `frontend/` nach jedem Blender-Export; Decoder im GLTFLoader). Positionen bleiben float,
  Texturen unverändert; 41 → 21 MB ohne sichtbaren Unterschied.
- **Teile = Kosmetik-Slots** (frei wählbar, nie ein Vorteil):
  | Slot | Varianten | Status |
  |---|---|---|
  | `bar` | drop · flat · riser · bullhorn | gebaut |
  | `brake` | disc · rim | gebaut |
  | `wheel` | Hochprofil · Flachprofil · klassisch gespeicht | als Nächstes |
  | `tire` | slick · gravel · Stollen (Breite folgt der Rahmen-Familie) | als Nächstes |
  | später | Antrieb (1×/2×/Singlespeed) · Sattel · Extras (Schutzbleche, Träger, Flaschenhalter, Licht) | offen |
- **Farbe: feste Paletten** wie beim Creator — diskrete IDs mit festem Hex, je eine
  Palette für **Rahmenlack** und **Leucht-Akzent** (kein freier Farbwähler).
- Offen: welche Teile gratis, welche über Gold/Shop (§6) — Datenmodell trägt beides.

### Weiter offen (Katalog wächst, Schema nicht)
Handschuhe, Socken/Überschuhe, Sommersprossen/Make-up, Regen-/Winter-Sets, Titel/Rahmen/
Abzeichen (§11), Kollektionen mit **rein kosmetischen** Set-Boni, Pose-/Animations-Varianten.

## 3.1 Charakter-Creator 2D v1.0 (eingefroren)

Die **Identität** (Gesicht, Haut, Haare, Augen, Nase, Mund, Kinn, Bart) ist ein
**eigenes, festgezurrtes System** (`src/saddlequest/character.py`), getrennt von
der Garderobe. Vom Designer/Product-Owner **eingefroren**: IDs werden **nicht**
umbenannt, keine Varianten/Zusatz-Systeme dazu. Farben sind **feste Paletten**
(diskrete IDs mit Hex), kein freier Wähler.

**Wirtschafts-Trennung (festgelegt):**
- **Identität = immer gratis.** Der Creator kostet nie Gold (Tag-1-Magie).
- **Garderobe = Gold/Shop.** Nur Klamotten (Trikot), Helme, Brillen und
  Bike-Skins sind käuflich (`cosmetics.py`).
- *Später denkbar:* Erst-Erstellung gratis, spätere **Komplett-Umgestaltung** des
  Chars einmalig gegen Gold. Datenmodell trägt das ohne Umbau.

**Parameter (frozen IDs), Default = technische neutrale Referenz:**

| Kategorie | Parameter (IDs) | Default |
|---|---|---|
| Character | Grundgesicht `BF01–08`, Hautton `ST01–10` (Farbe) | BF01 · ST05 |
| Hair | Frisur `HS01–16`, Haarfarbe `HC01–10` (Farbe), Bart `FH01–10` | HS08 · HC03 · FH01 |
| Eyes | Augenform `ES01–06`, Augenfarbe `EC01–08` (Farbe), Brauen-Form `EB01–06`, Brauen-Dicke `ET01–03` | ES01 · EC02 · EB01 · ET02 |
| Nose | Nasenform `NS01–06`, Nasengröße `NZ01–03` | NS01 · NZ02 |
| Mouth | Mundform `MS01–05`, Breite `MW01–03`, Lippenhöhe `LH01–03`, Projektion `LP01–03`, Ober-/Unterlippe `LR01–03` | MS01 · MW02 · LH02 · LP02 · LR02 |
| Chin | Kinnform `CS01–04` | CS01 |

**Abgeleitet (keine eigenen Regler):** Augenbrauen- **und** Bartfarbe folgen der
aktiven Haarfarbe (`HC`).

**Namen sind frozen (Designer):** Die per-ID-Namen für Frisur (`HS`), Bart (`FH`),
Haarfarbe (`HC`) und Augenfarbe (`EC`) sind die vom Designer festgezurrten
(englischen) Namen — **nicht** übersetzen (sonst Drift). Die Hex-Werte folgen dem
Namen. Es gibt bewusst **kein „Glatze"** (kürzeste Frisur ist `HS01` Uniform Buzz);
`HS16` ist ein „High Compact Bun".

**Renderer-Klassifikation (nicht alles ist eine flache PNG-Ebene):** Das Datenmodell
speichert **jeden** Parameter als diskrete ID (nichts wird „kollabiert", 17 IDs
bleiben) — die Realisierung entscheidet der spätere Renderer. Vom Designer
festgezurrt (Freigabe v1.0):
- **`base_face` + `chin_shape`** → **kombinierte** vor-gerenderte Face-Geometrie
  (max. 8×4 = 32), **kein** sichtbarer Kinn-Patch (Naht-/Doppelkontur-Risiko). Die
  Config bleibt getrennt (`base_face`/`chin_shape`), der Renderer löst sie intern auf.
- **Farbe (`skin_tone`/`hair_color`/`eye_color`)** → **material-erhaltende
  Colorization** (Grau-Master + Farb-/Tonwert-Maske + Gradient-Map/LUT), **nicht**
  roher `grey × hex`-Multiply. Der Hex in der Registry ist ein Referenz-/Vorschauwert;
  der finale Renderer koloriert material-treu (HC01 säuft nicht ab, HC09/HC10 brennen
  nicht aus; Iris behält innere Variation + Limbal-Ring).
- **`eyebrow_shape` × `eyebrow_thickness`** → vor-gerendert (6×3 = 18 stabile Assets).
- **`nose_shape` × `nose_size`** → kontrollierte Deformation **oder** vor-gerendert;
  `NZ` ist **kein** uniformer Scale (Nasenwurzel fix, NS-Identität bleibt).
- **Mund** (`mouth_shape`+`mouth_width`+`lip_height`+`lip_ratio`) → parametrische
  kontrollierte Deformation je MS-Basis; **`lip_projection`** als Shading-Overlay
  (Tiefe, in frontaler 2D nicht als Scale darstellbar).

Renderer-Optimierungen dürfen das semantische Datenmodell **nie** verändern.

**Architektur:** Eine autoritative Registry (`character.py`) → API
(`/me/character`, `/me/character/registry`) → Frontend-Creator (`/charakter`).
Die Vorschau läuft über einen **austauschbaren `CharacterPreview`-Adapter**
(vorerst Platzhalter-SVG); dieselbe `CharacterConfig` ist später unverändert
Eingabe für den 2D-/3D-Renderer — nur stabile IDs, keine Render-Details.

> **Noch offen:** Onboarding-Creator (gleich beim Anlegen, §5); Ersatz der
> Platzhalter-Grafik durch Designer-Ebenen (je Parameter eine Ebene auf
> gemeinsamem Raster, §3 Produktion) — beides ohne Datenmodell-Änderung.

## 4. Datenmodell (klein bauen, offen halten)

Leitplanke: **Neue Teile = neue Katalog-Einträge, kein Schema-Change.**

- `Appearance` (pro Nutzer): Map `slot → { item_id, tint? }`.
  - `tint` optional als Hex/HSV → **ein** Trikot-Item deckt viele Farben ab, statt
    pro Farbe ein eigenes Item (verhindert Katalog-Explosion). V1 kann feste Farben
    liefern, das Feld ist aber von Anfang an da.
  - **`item_id = null` = „keiner"** (Helm/Brille/Bart ausgeblendet) — ein normaler
    Wert, kein Sonderfall.
  - **Figur-Basis** (`figure_base`-Slot: `male`/`female`): Default aus `user.sex`,
    per Slot überschreibbar (rein kosmetisch). Steuert die Basis-Silhouette.
  - Default = kostenloses Starter-Set.
- `Bike`: bekommt Lack-Felder (`paint`, später `deco`) — **pro Rad**, nicht pro Nutzer.
- `CosmeticItem` (Katalog, Code oder Tabelle): `id, slot, name, rarity, z_index,
  set_id?, source, unlock_rule`.
  - `source`: `free` / `earned` (Quest·Abzeichen) / `shop` (Gold-Preis) / `paid` (Echtgeld, später).
  - `z_index`: feste Layer-Reihenfolge, damit neue Slots sauber einsortieren.
- `OwnedCosmetic` (pro Nutzer): welche Items freigeschaltet sind.
- **Gold**-Kontostand (pro Nutzer) + Transaktionen (verdient/ausgegeben).

Die generische `source`/`unlock_rule`-Trennung heißt: Echtgeld später ist nur ein
neuer `source`-Wert, **kein** Umbau.

## 5. Editor / Creator UX

- **Onboarding-Creator:** gleich beim Anlegen, leicht, nur aus dem Gratis-Set
  (Haut/Haare/Augen/Trikot). Tag-1-Magie „bau deinen Fahrer", bevor die erste
  Fahrt kommt (§18 Loveable-Test).
- **Umkleide** (am Spiegel/Profil, rückwirkend): Slots mit Besitz; gesperrte Teile
  zeigen den Freischalt-Weg (erfahren **oder** kaufen). Figur aktualisiert live.

## 6. Währung „Gold" & Shop

- **Verdienen:** etwas Gold pro Quest/Abzeichen. Kandiszucker — nett, nie Pflicht,
  nie Vorteil (§11).
- **Shop:** bekannte, direkt sichtbare Kosmetik gegen Gold. Manche Teile nur via
  Achievement (Prestige, nicht käuflich).
- **Kein** Echtgeld-Zufallskauf.

## 7. Echtgeld (bewusst vertagt, §11)

Nur bekannte, direkt sichtbare Kosmetik gegen Geld — nie Zufall, nie Vorteil.
Braucht Payment (z. B. Stripe) + Recht (Impressum/AGB/Widerruf digitale Güter).
Erst **nach** bewiesener Bindung — also spät. Datenmodell ist dafür vorbereitet
(`source: paid`), mehr nicht.

## 8. Bau-Reihenfolge (Tiefe vor Breite, §19)

- **Phase 0 — sofort sichtbar, keine neuen Daten:** neue Steh-Pose + Form-Stufe
  vom Trikot aufs verdiente Rang-Emblem umziehen. Damit ist die Figur bereit,
  gewählte Kosmetik zu tragen.
- **Phase 1:** `Appearance`-Modell + Gratis-Starter-Set + Umkleide-Editor +
  Onboarding-Creator. **Noch ohne Währung.**
- **Phase 2:** Gold verdienen (pro Quest/Abzeichen) + Kosmetik-Shop (ausgeben) +
  erspielbare Teile.
- **Phase 3 (vertagt):** Echtgeld-Kosmetik (Payment + Recht), erst nach den
  §11-Bedingungen.
