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

> **Der finale Look kommt von einem Grafiker/Designer.** Die aktuellen SVGs sind
> bewusst funktionale Platzhalter. Der modulare Slot-Aufbau ist genau dafür da:
> Der Designer liefert je Slot ein SVG-Teil, das Datenmodell bleibt unberührt.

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

### V1 (bewusst klein, aber genug für ein Gesicht)
- **Fahrer:** Hautton, Haare (Stil + Farbe), **Augen (Form + Farbe)**, **Bart** (inkl.
  „keiner"), Augenbrauen, Helm, Brille, Trikot (Design + Farbe)
- **Helm & Brille haben den Wert „keiner"** (ausgeblendet) — nur so sieht man Haare,
  Augen und Bart überhaupt. Das ist ein normaler Slot-Zustand, kein Sonderfall.
- **Rad:** Lackierung (Typ/Form folgt dem aktiven Stall-Rad, ist kein Slot)

### Zukunft (nicht V1 — Katalog wächst, Schema nicht)
Nur damit V1 nichts verbaut. Alles rein kosmetisch, nie Vorteil.
- **Fahrer:** Handschuhe, Hose/Bib, Socken, Schuhe/Überschuhe, Frisuren-Vielfalt,
  Sommersprossen/Make-up, Statur (kosmetisch, **nicht** an Fitness gekoppelt),
  Regen-/Winter-Sets (evtl. an echtes Wetter gekoppelt), Arm-/Beinlinge.
- **Rad:** mehrere Lack-Zonen (Rahmen/Gabel/Laufräder), Decals, Sattel-/Reifenfarbe,
  Flaschen, Lampen, Bikepacking-Taschen. (Rad-**Typ/Form** kommt weiter aus dem Stall.)
- **Neben der Figur:** Titel, Rahmen, Abzeichen (eigene Ausdrucks-Slots, §11).
- **Kollektionen:** zusammengehörige Fahrer+Rad-Sets; Set-Boni **rein kosmetisch**
  (z. B. ein Titel), nie Gameplay.
- **Pose-/Animations-Varianten** später (Winken, Siegerpose) — modular über SVG.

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
