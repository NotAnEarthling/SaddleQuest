// Feature-Flags: Bereiche, die im Design schon stehen, fachlich aber noch nicht
// entschieden sind (§21 „Offene Entscheidungen").
//
// Bewusst Konstanten statt Env-Variablen: So faellt der abgeschaltete Code beim
// Build raus, statt als toter Zweig mitzureisen. Umschalten = eine Zeile hier.
//
// Stand 23.07.2026: alle drei aus. Die Design-Entwuerfe liefern Belohnungen und
// Kosmetik zwar mit (dort default an, Messstufe default aus), aber im Backend
// gibt es dafuer weder Modell noch Endpoint — und Nils will die drei Bereiche
// erst noch durchsprechen. Bis dahin zeigt die Oberflaeche nichts davon, statt
// Platzhalter zu behaupten, die es nicht gibt (§3 „ehrlicher Spiegel").

// Verdienbare Belohnungen: Titel, Proviant, Truhen (§11).
export const showRewards = false;

// Ausdrucks-Oekonomie: Rahmen, Trikots, Abzeichen fuer den Spiegel (§11).
export const showCosmetics = false;

// Datenguete-/Messstufe als sichtbare Leiter GPS -> HF -> Watt (§7/§16).
export const showSensors = false;

// Hand-Auswahl des Saison-Fokus auf dem Spiegel (§12). Erstmal aus: Eine aktive
// Kampagne setzt den Fokus ohnehin selbst (campaign.focus ueberschreibt user.focus
// in services.py), darum ist die Hand-Auswahl fuer den Normalfall redundant.
// Backend + FocusPicker bleiben — bei Bedarf hier auf true.
export const showFocusPicker = false;

// Tages-Quest-Karte auf dem Spiegel (Dashboard). Erstmal aus (Nutzerwunsch,
// 23.09.2026) — die Quests-Seite bleibt der Ort dafuer. Komponente + Route
// bleiben unangetastet, bei Bedarf hier auf true.
export const showDashboardQuest = false;

// 3D-Charakter auf der Karte statt des Punkts (Nutzerwunsch, 01.10.2026):
// steigt aufs Rad beim Fahren, schiebt es beim Laufen. Baustelle — Rad +
// Animations-Zustandsmaschine stehen, der Rumpf ist noch ein Platzhalter-
// Primitiv statt des echten Ready-Player-Me-Avatars (braucht erst eine
// Subdomain, siehe components/CharacterRig3D.tsx). Erst auf true, wenn
// beides steht und auf dem Pi geprüft ist (Gewicht! three.js kommt frisch
// dazu).
export const showMapAvatar3D = false;
