// TypeScript-Spiegel der Pydantic-Schemata (api/schemas.py).

// Ein Rad im Stall (§13, BikeOut). Radtyp/Gewicht/E-Bike hängen hier, nicht mehr
// am Nutzer — ein Nutzer kann mehrere Räder haben und je Fahrt wechseln.
export interface Bike {
  id: number;
  name: string;
  bike_type: string;
  bike_weight_kg: number;
  // E-Bike? Setzt die Liga: Fahrten damit ohne Powermeter/HF bekommen keinen
  // Watt-Rang (§6/§8). Orthogonal zum Typ (ein E-Rennrad ist Typ „road").
  is_ebike: boolean;
  // Standard-Rad (Upload-Vorbelegung) — genau eines je Nutzer.
  is_default: boolean;
  // Aus dem Stall genommen, aber wegen alter Fahrten behalten (§3).
  archived: boolean;
  // Rad-Umbau: {fach: item_id} (cosmetics.BIKE_SLOTS), vom Server vollständig aufgefüllt.
  look: Record<string, string>;
}

// Ein neues Rad (BikeIn) bzw. Änderung (BikeUpdateIn). Beim Update setzt
// is_default=true dieses Rad zum Standard (die anderen verlieren es).
export interface BikeInput {
  name: string;
  bike_type: string;
  bike_weight_kg: number;
  is_ebike: boolean;
  is_default?: boolean;
}

export interface User {
  id: number;
  // Login-Kennungen (UserOut); null bei intern angelegten profil-only Nutzern.
  email?: string | null;
  // Wurde die E-Mail per Link bestätigt (§17)? Für sich allein kein Gate —
  // ein ausgenommenes Bestandskonto kann unbestätigt UND trotzdem nutzbar sein.
  email_verified?: boolean;
  // Greift das Pflicht-Gate GERADE für dieses Konto (fast jede Route 403)?
  // Das entscheidet über den Sperrbildschirm, nicht email_verified allein.
  verification_required?: boolean;
  username?: string | null;
  name: string;
  rider_weight_kg: number;
  // Wann das Gewicht zuletzt bestätigt wurde; null bei Bestandskonten von vor
  // dieser Funktion (§16).
  rider_weight_updated_at?: string | null;
  // Ist die Gewichts-Bestätigung fällig? Reine Anzeige-Hilfe fürs
  // Erinnerungs-Band, kein Gate (§4).
  weight_checkin_due?: boolean;
  sex: string;
  birth_year: number;
  // Fokus-Deklaration (§12): der Wunsch, nicht die Messung. Lenkt nur, welche
  // Quests kommen — nie das Auto-Skilling.
  focus: string | null;
  // Der Stall (§13): alle Räder des Nutzers, archivierte inklusive.
  bikes: Bike[];
  // Darf dieser Nutzer die interne Verwaltung (/door) sehen? Kommt aus der
  // Admin-Allowlist der Server-Umgebung — nur ein UI-Hinweis, die Berechtigung
  // erzwingt der Server bei jedem /door-Aufruf selbst.
  is_admin?: boolean;
  // „Gold" — weiche Ausdrucks-Währung (§11). Kandiszucker, nie ein Vorteil.
  gold?: number;
  // Willkommens-Tutorial schon gesehen? Neu = false → einmal automatisch zeigen.
  tutorial_seen?: boolean;
  // Fehlt die Zustimmung zur aktuellen Fassung der Rechtstexte? Dann zeigt
  // App.tsx das Zustimmungs-Fenster (pages/ConsentRequired).
  consent_required?: boolean;
  terms_version?: string | null;
}

// Ein Slot-Wert des Aussehens (§ docs/charakter.md): gewähltes Teil + optionale
// Färbung. item_id = null heißt „keiner" (Helm/Brille/Bart aus).
export interface SlotValue {
  item_id: string | null;
  tint?: string | null;
}

// Das gewählte Aussehen der Figur + der aufgelöste figure_base (aus sex, falls
// nicht gesetzt). Die Grafik pro Slot kommt später (Designer); das Modell steht.
export interface Appearance {
  slots: Record<string, SlotValue>;
  resolved_figure_base: string;
}

// Ein Kosmetik-Teil aus dem Katalog, mit Besitz-Status (§ cosmetics.py).
export interface CosmeticItem {
  id: string;
  slot: string;
  name: string;
  rarity: string;
  source: string; // "free" | "earned" | "gold"
  price: number;
  unlock_level: number;
  owned: boolean;
  // null wenn owned; sonst "gold" (kaufbar) oder erspielbar: "level" | "badge" | "campaign".
  locked_reason: string | null;
  // Erspielbare Teile: wie man sie bekommt („Ab Level 5“, „Abzeichen … in Gold“).
  unlock_hint?: string | null;
  // Rad-Umbau: Palettenfarbe (#rrggbb), Varianten-Name im Rad-Modell, Oberfläche
  // ("chrome" | "pearl" | "neon").
  hex?: string | null;
  variant?: string | null;
  finish?: string | null;
}

// Der Katalog aus Nutzersicht: Kontostand, Level, alle Teile mit Status.
export interface Cosmetics {
  gold: number;
  level: number;
  items: CosmeticItem[];
}

// --- Charakter-Identität (§ character.py, Creator 2D v1.0) --------------------
// Die KOSTENLOSE Identitäts-Schicht (Gesicht/Haut/Haare/…), getrennt von der
// Gold-Garderobe. Nur stabile frozen-IDs {parameter: id} — dieselbe Config ist
// später unverändert Eingabe für den 3D-Avatar.
export type CharacterConfig = Record<string, string>;

export interface CharacterState {
  config: CharacterConfig;
  // Abgeleitete Werte (KEINE Regler): eyebrow_color, facial_hair_color = Haarfarbe.
  derived: Record<string, string>;
  // Die neutrale Referenz-Config — Grundlage für „Zurücksetzen".
  default: CharacterConfig;
  // Je gespeichert? false → der Editor startet den Schritt-für-Schritt-Assistenten.
  created?: boolean;
}

// Eine wählbare Option (mit Hex nur bei Farb-Parametern).
export interface CharacterOption {
  id: string;
  label: string;
  order: number;
  hex: string | null;
}

// Ein Parameter mit seinen Optionen (die UI wird daraus erzeugt, nie doppelt gepflegt).
export interface CharacterParam {
  key: string;
  label: string;
  order: number;
  default: string;
  is_color: boolean;
  options: CharacterOption[];
}

// Eine Creator-Kategorie (Character/Hair/Eyes/Nose/Mouth/Chin).
export interface CharacterCategory {
  category: string;
  params: CharacterParam[];
}

export type CharacterRegistry = CharacterCategory[];

// Ein Nutzer in der internen Verwaltung (/door, AdminUserOut). Bewusst sparsam:
// keine Geheimnisse, nur was zum Zuordnen und Zurücksetzen nötig ist.
export interface AdminUser {
  id: number;
  name: string;
  email?: string | null;
  username?: string | null;
  created_at?: string | null;
  ride_count: number;
  is_admin: boolean;
  gold: number;
}

// Registrierung fragt genau EIN Rad ab (Typ/Gewicht/E-Bike) — das wird das erste
// Standard-Rad im Stall. Diese Felder liegen nicht (mehr) am User selbst.
export type NewUser = Omit<User, "id" | "focus" | "bikes"> & {
  bike_weight_kg: number;
  bike_type: string;
  is_ebike: boolean;
  // Optional schon beim Anlegen: Der Wunsch ist da, bevor die erste Fahrt
  // hochgeladen ist. Wirkt aber erst NACH der Aufnahmeprüfung (§7) — deren
  // Quest ist fix, damit die Einstufung vergleichbar bleibt.
  focus?: string | null;
};

// Registrierung (§17): Konto-Daten PLUS Profil in einem Schritt.
export type RegisterPayload = NewUser & {
  email: string;
  username: string;
  password: string;
} & ConsentPayload;

// Die drei Häkchen (Rechtstexte, Gesundheitsdaten nach Art. 9 DSGVO, Alter 16
// bzw. Eltern) — bei der Registrierung und beim Nachholen (POST /me/consent).
export interface ConsentPayload {
  accept_terms: boolean;
  health_consent: boolean;
  age_confirmed: boolean;
}

// Änderbare FAHRER-Angaben (§16). Spiegelt ProfileIn im Backend: Radtyp/Gewicht/
// E-Bike sind seit dem Stall (§13) je Rad (siehe /me/bikes), nicht mehr im Profil.
// Fahrergewicht wirkt ab der nächsten Fahrt, Geschlecht/Geburtsjahr sofort.
export interface ProfileUpdate {
  rider_weight_kg: number;
  sex: string;
  birth_year: number;
}

export interface LoginPayload {
  identifier: string; // E-Mail ODER Nutzername
  password: string;
  // „Angemeldet bleiben"-Häkchen -> dauerhaftes Cookie (Auto-Login).
  remember_me: boolean;
}

export interface Ride {
  id: number;
  name: string | null;
  source_format: string;
  // Sportart laut Datei (Rohwert, z. B. "racebike"); null = keine Angabe oder
  // unbekanntes Vokabular. Nicht-Rad wird gar nicht erst verbucht (§3).
  sport: string | null;
  start_time: string;
  // Bruttodauer [s]: Ende − Start, inklusive Pausen.
  duration_s: number;
  // Zeit in Bewegung [s]; null bei Fahrten von vor der Einführung.
  moving_time_s: number | null;
  distance_m: number;
  // Summierte Höhenmeter; null ohne Höhendaten oder bei Bestandsfahrten.
  ascent_m: number | null;
  // Höchstgeschwindigkeit [m/s], bestes 5-Sekunden-Mittel; null wie oben.
  top_speed_mps: number | null;
  best_5min_w: number | null;
  best_20min_w: number | null;
  normalized_power_w: number | null;
  intensity_factor: number | null;
  effort_score: number | null;
  // Selbsteinschätzung „Wie hart war das?" (1–10, §8); null = unbeantwortet.
  rpe: number | null;
  best_20min_hr: number | null;
  // Score-Quelle (§15): "power" = Powermeter, "hr" = Herzfrequenz, "gps" = Schätzung,
  // "time" = nur Bewegungszeit (Rolle ohne Watt/Puls).
  score_source: string | null;
  // Deklariert als E-Bike (§6/§8): ohne Powermeter keine Watt-Kennzahlen,
  // Distanz/Tempo/Erkundung bleiben.
  is_ebike: boolean;
  // Heimtrainer-Fahrt (Zwift, Rolle): keine Karte/Erkundung, km sind virtuell.
  indoor?: boolean;
  // Das Rad aus dem Stall (§13), mit dem gefahren wurde; null bei Bestandsfahrten.
  bike_id: number | null;
  surface_shares: Record<string, number>;
  // Auto-Skilling (§12): Punkte je Tree aus dieser Fahrt.
  skill_points: Record<string, number>;
  // Neu befahrener Schotter dieser Fahrt [m] (§10 Typ 4); null ohne OSM-Abgleich.
  new_gravel_m: number | null;
}

// Verdichtete Zeitreihe einer Fahrt (TrackOut) — Karte + Kurven (§3).
// Parallele Arrays: t/lat/lon/speed sind immer voll, ele/hr/power sind null,
// wenn die Datei den Kanal gar nicht trug. Einzelne null-Werte in einem
// vorhandenen Kanal sind Lücken — die x-Achse (t) verrutscht nie.
export interface Track {
  available: boolean;
  // Heimtrainer-Fahrt: lat/lon leer (keine Weltposition), Kurven gibt es.
  indoor?: boolean;
  // Zahl der Punkte (= Länge von t); 0, wenn kein Track gespeichert ist
  // (Bestandsfahrt von vor der Einführung, Datei gelöscht).
  point_count: number;
  // Sekunden seit Fahrtbeginn — die gemeinsame x-Achse aller Kurven.
  t: number[];
  lat: number[];
  lon: number[];
  // Tempo [m/s] je Punkt (0 im Stand).
  speed: number[];
  // Höhe [m]; null = keine Höhendaten (oder Lücke).
  ele: (number | null)[] | null;
  // Herzfrequenz [bpm]; null = keine HF-Aufzeichnung.
  hr: (number | null)[] | null;
  // Ehrliche Watt [W] (Powermeter/Physik); null = keine ehrliche Serie
  // (E-Bike ohne Powermeter, §8) oder Lücke.
  power: (number | null)[] | null;
  // Echte Min/Max je Kanal aus der VOLLEN Fahrt, unabhängig von der Stride-
  // Verdichtung der Arrays oben — damit eine Achsen-Beschriftung nie einen
  // echten Extremwert verschweigt (§3). null bei Bestandsfahrten ohne Track.
  ranges: TrackRanges | null;
}

export interface TrackRanges {
  speed: [number, number];
  ele: [number, number] | null;
  power: [number, number] | null;
  hr: [number, number] | null;
}

export interface Status {
  ride_count: number;
  ftp_w: number | null;
  // Schwellen-Herzfrequenz [bpm] (§15); null ohne HF-Aufzeichnung.
  lthr_bpm: number | null;
  wkg_age_graded: number | null;
  form_stufe: string | null;
  // Unterstufe (§6): 3 = III (Einstieg) … 1 = I; Form-XP-Balken 0–1.
  form_division: number | null;
  form_progress: number | null;
  fitness: number | null;
  fatigue: number | null;
  freshness: number | null;
  // Mana als Anteil 0..1 — die einzige Form, in der die Frische sichtbar wird
  // (§9). Bezugsgröße ist die eigene Form, nicht eine feste Skala (§3).
  mana: number | null;
  // Zieht die Übertrainings-Bremse (Gate 1) heute an? Dieselbe Wahrheit wie die
  // Quest. Nur dann darf der Spiegel „Rast" kommandieren — sonst ist niedriges
  // Mana bloß Info (Einschwingen/geringe Form), kein Widerspruch zum Boss (§9).
  recovery_advised: boolean;
  // Permanente Achse (§5): Level sinkt nie, XP nur durch echtes Fahren.
  level: number;
  total_xp: number;
  xp_into_level: number;
  xp_for_next_level: number;
  // RPE-Kalibrier-Faktor der Coaching-Last (§8); 1,0 = neutral.
  rpe_calibration: number;
  // True in den ersten ~6 Wochen: Form/Mana schwingen sich noch ein und lesen
  // sich strukturell zu niedrig — der Spiegel erklärt das, statt zu schönen (§3).
  form_ramp_up: boolean;
  // Auto-Skilling (§12): Gesamt-Skillpunkte je Tree. GEMESSEN, nicht gewählt —
  // Punkte fließen dahin, wo echte Arbeit erbracht wurde.
  skills: Record<string, number>;
  // Erklärter Fokus (§12): der Wunsch. null = nicht festgelegt.
  focus: string | null;
  // Abgeleitetes Revier (§9): "flach" | "huegelig"; null = unbekannt (nur
  // Bestandsfahrten). Median-hm/km + Stichprobengröße machen es nachprüfbar.
  terrain: string | null;
  terrain_median_m_per_km: number | null;
  terrain_sample_size: number;
  // Wöchentliche Verfügbarkeit (§9): 7 Flags Mo…So. Immer voll besetzt
  // (nicht gesetzt = jeden Tag frei).
  availability: boolean[];
  // Ob eine Kalender-ICS-Adresse hinterlegt ist (§9). Nur der Zustand — die
  // geheime URL selbst gibt der Server nie zurück.
  calendar_connected: boolean;
  // E-Bike-Explorer (§13): kein Watt-Fitness-Rang, aber echte Progression aus
  // Fahrzeit. Der Spiegel zeigt „Entdecker" statt „noch nicht eingestuft".
  is_ebike: boolean;
  // Aufnahmeprüfung bestanden? Muskelrad über die Schwelle, E-Bike über die
  // Dauer. Der Onboarding-Guard hängt daran.
  onboarding_done: boolean;
  // Wohin die Arbeit bisher floss — als Vorschlag, damit statt eines leeren
  // Formulars etwas dasteht. Beobachtung, keine Vorschrift; null, solange es
  // nichts zu beobachten gibt.
  suggested_focus: string | null;
}

// --- Verlauf (§3/§5): der Spiegel als Zeitreihe ---

export type HistorySpan = "weeks" | "months" | "years";

export interface HistoryPoint {
  // Beginn des Zeitraums (ISO-Datum).
  day: string;
  // Bestand: Stand am ENDE des Zeitraums.
  fitness: number;
  fatigue: number;
  mana: number;
  // Kumulierte Skillpunkte je Tree; steigen nur (§5/§11).
  skills: Record<string, number>;
  // Fluss: Summe über den Zeitraum.
  load: number;
  distance_m: number;
  duration_s: number;
  ride_count: number;
  // Zeit in Bewegung [s] — ohne Ampeln und Pausen.
  moving_time_s: number;
  // Beste 20 Minuten IM Zeitraum [W]; null ohne Fahrt ab 20 Minuten. Zeigt die
  // KAPAZITÄT. Bewusst nicht die „Schwelle" aus dem Status — die ist ein
  // Höchststand über alle Fahrten und fällt nie, wäre als Zeitreihe eine Lüge.
  best_20min_w: number | null;
  // Höchste Spitze [m/s] — bestes 5-Sekunden-Mittel, nicht der rohe Maximalwert
  // (der wäre GPS-Rauschen). null bei Fahrten von vor der Einführung: deren
  // Datei ist gelöscht, das lässt sich nicht nachholen.
  top_speed_mps: number | null;
  // Netto-Schnitt [m/s]: Strecke ÷ Bewegungszeit. null wie oben.
  avg_speed_mps: number | null;
  // Mittlere Normalized Power [W] — die INTENSITÄT („wie hart"), nicht die
  // Kapazität („wie stark"). null, wenn keine Fahrt Watt hergab.
  normalized_power_w: number | null;
}

export interface History {
  span: HistorySpan;
  // Verdichtung, die zum Fenster gehört: "day" | "week" | "month".
  bucket: string;
  points: HistoryPoint[];
}

// i18n-Vertrag (Block B): Das Backend liefert Schlüssel + Zahlen; das Frontend
// rendert den Text daraus und nutzt die deutschen Felder nur als Fallback.
export type QuestParams = Record<string, number | string | boolean>;

export interface DailyQuest {
  quest_type: string;
  title: string;
  narrative: string;
  workout: string;
  duration_min: number | null;
  intervals: [number, number] | null;
  reason: string;
  title_key?: string;
  narrative_key?: string;
  workout_key?: string;
  reason_key?: string;
  params?: QuestParams;
}

export interface WeeklyQuest {
  title: string;
  narrative: string;
  rides_target: number;
  hard_rides_target: number;
  rides_done: number;
  hard_rides_done: number;
  title_key?: string;
  narrative_key?: string;
  params?: QuestParams;
}

// Erkundungs-Quest (§10 Typ 4): immer offen, leistungsunabhängig (additiv).
export interface Exploration {
  quest: DailyQuest;
  explored_cell_count: number;
  last_new_gravel_m: number | null;
  completed: boolean;
}

// Worauf die heutigen Quests abgestimmt sind (§9, standortbezogen) — sichtbar
// gemacht, damit die Anpassung nachvollziehbar ist (§3).
export interface QuestContext {
  // Gelände am Fahrort: "flach" | "huegelig" | null (unbekannt).
  terrain: string | null;
  // Woher das Gelände stammt: "location" (Höhen-Relief) | "history" | null.
  terrain_source: string | null;
  // Woher der Ort stammt: "gps" | "last_ride" | null.
  location_source: string | null;
  // Weht am Ort heute kräftig Wind?
  windy: boolean;
}

// --- Kampagnen / Story-Bögen (§10 Typ 3) ---

export interface CampaignGoal {
  label: string;
  current: number;
  target: number;
  done: boolean;
}

// Der Stand der laufenden Kampagne — Grundlage für Kurzband und Kampagnen-Seite.
export interface ActiveCampaign {
  campaign_id: string;
  title: string;
  subtitle: string;
  narrative: string;
  title_reward: string;
  focus: string;
  chapter_index: number;
  chapter_count: number;
  chapter_title: string;
  chapter_narrative: string;
  chapter_workout: string;
  chapter_kind: string; // "build" | "specific" | "recovery" | "finale"
  goals: CampaignGoal[];
  fraction: number;
  // Alle Etappen (Titel + Art) für den Kartenpfad.
  chapters: { title: string; kind: string }[];
}

export interface CampaignCatalogItem {
  id: string;
  title: string;
  subtitle: string;
  focus: string;
  narrative: string;
  title_reward: string;
  chapter_count: number;
}

export interface CampaignRecord {
  campaign_id: string;
  title: string;
  completed_at: string;
}

export interface CampaignsOverview {
  active: ActiveCampaign | null;
  suggested_id: string;
  catalog: CampaignCatalogItem[];
  chronik: CampaignRecord[];
}

// --- Monats-Rückblick (§11, GET /api/me/recap) ---

export interface RecapMetrics {
  ride_count: number;
  distance_km: number;
  ascent_m: number;
  moving_hours: number;
  xp: number;
}

export interface RecapBest {
  longest_ride_km: number | null;
  most_ascent_m: number | null;
  best_20min_w: number | null;
  top_speed_kmh: number | null;
}

export interface RecapMilestones {
  stufe_start: string | null;
  stufe_end: string | null;
  new_pois: number;
  completed_campaigns: string[];
}

export interface MonthRef {
  year: number;
  month: number;
}

export interface Recap {
  year: number;
  month: number;
  has_rides: boolean;
  metrics: RecapMetrics;
  previous: RecapMetrics;
  best: RecapBest;
  milestones: RecapMilestones;
  available_months: MonthRef[];
}

// Build-Metadaten der laufenden Instanz (§21, GET /api/version).
export interface VersionInfo {
  version: string;
  commit: string;
  commit_short: string;
  build_time: string;
}

export type DoneBasis = "measured" | "estimated";

// Wochenvorschau mit Soll/Ist (core/week_plan.py). Die Vorschau rechnet der Server
// bei jedem Abruf aus den echten Fahrten neu; nichts davon ist festgeschrieben.
export interface WeekQuestBrief {
  quest_type: string;
  title: string;
  title_key?: string;
  workout: string;
  workout_key?: string;
  params?: QuestParams;
}

export interface WeekDay {
  day: string; // ISO-Datum
  status: "past" | "today" | "planned";
  quest: WeekQuestBrief | null; // null = Ruhetag / nichts geplant
  planned_min: number;
  ridden_min: number;
  ridden_hard: boolean;
}

export interface WeekPlan {
  monday: string;
  planned_min: number;
  ridden_min: number;
  rides_target: number;
  rides_done: number;
  hard_target: number;
  hard_done: number;
  days: WeekDay[];
}

export type SwapKind = "shorter" | "easier" | "longer";

export type GoalKind = "race" | "climb" | "tour";

// Workout-Export der Tagesquest (core/workout): FIT-Zielbereiche, das erste ist
// die Empfehlung ("power" nur mit Powermeter, "hr" nur mit bekannter Schwellen-HF).
export type WorkoutTarget = "power" | "hr" | "none";
export type WorkoutFormat = "fit" | "zwo" | "mrc" | "erg";
export interface WorkoutExportInfo {
  // Dateiformate; "erg" (Watt) nur mit gemessener FTP.
  formats?: WorkoutFormat[];
  targets: WorkoutTarget[];
  default_target: WorkoutTarget;
  total_min: number;
  // intervals.icu verbunden? Dann gibt es „An intervals.icu senden".
  intervals_connected?: boolean;
}

// Saisonziel mit heutiger Phase (core/season_goal).
export interface SeasonGoal {
  name: string;
  date: string;
  kind: GoalKind;
  phase: "base" | "build" | "recovery" | "taper" | "event" | null;
  days_left: number;
}

export interface Quests {
  daily: DailyQuest;
  // Tages-Quest heute durch echte Fahrten erfüllt (§10)? Dann zeigt die UI
  // „erledigt ✓" + Ruhe-Hinweis, statt weiter zur selben Einheit zu drängen.
  daily_done: boolean;
  // Worauf „erledigt" beruht: echte Zonenprüfung mit Watt/Puls ("measured")
  // oder Näherung ohne Messdaten ("estimated", reine GPS-Fahrt); null sonst.
  daily_done_basis?: DoneBasis | null;
  // Quest-Tausch: gewählte Variante (null = Vorschlag) + verfügbare Optionen.
  swap?: { kind: SwapKind | null; options: SwapKind[] } | null;
  weekly: WeeklyQuest | null;
  // Wochenvorschau (Soll/Ist) oder null vor der Aufnahmeprüfung.
  week?: WeekPlan | null;
  // Saisonziel oder null; Zeitbudget [h/Woche] oder null.
  goal?: SeasonGoal | null;
  weekly_hours?: number | null;
  exploration: Exploration | null;
  context: QuestContext;
  // Aktive Kampagne (§10 Typ 3) oder null — fürs Kurzband über den Quests.
  campaign: ActiveCampaign | null;
  // Wartungs-Quests aus der Werkstatt (max. 3, Sicherheit zuerst) oder null vor
  // der Aufnahmeprüfung.
  maintenance?: WorkshopDue | null;
  // Tagesquest als Workout aufs Radgerät, oder null (keine feste Einheit / erledigt).
  workout_export?: WorkoutExportInfo | null;
}

// --- POI-Erkundung / Entdecker-Karte (§10.1) ---

// Ein Punkt auf der Karte (PoiOut). Fog of War: `name` ist null, solange der
// Punkt nicht entdeckt (bzw. selbst angelegt) ist — dann zeigt die UI nur die
// Kategorie. `has_photo` sagt, ob es zur eigenen Entdeckung eine Trophäe gibt.
export interface Poi {
  id: number;
  source: string; // "osm" | "custom"
  category: string;
  latitude_deg: number;
  longitude_deg: number;
  discovered: boolean;
  name: string | null;
  has_photo: boolean;
}

// Ergebnis eines Live-Check-ins (DiscoveryResultOut). `within` = die Entdeckung
// zählt; `reason`: "ok" | "already" | "too_far" | "accuracy_too_poor".
export interface DiscoveryResult {
  within: boolean;
  reason: string;
  distance_m: number;
  poi: Poi;
}

// Kartenausschnitt (Süd/West/Nord/Ost) für die Viewport-Abfrage.
export interface Bbox {
  south: number;
  west: number;
  north: number;
  east: number;
}

// Aufgedeckte Erkundungs-Felder im Ausschnitt (AreasOut): (x,y)-Slippy-Kacheln
// bei `zoom`. Das Frontend legt Grau über alle NICHT enthaltenen Felder.
// Aufgedeckt werden Felder ausschließlich übers Fahren (Fahrt-Upload).
export interface Areas {
  zoom: number;
  tiles: [number, number][];
  // Gesamtzahl aller aufgedeckten Felder (nicht nur im Ausschnitt).
  total: number;
}

// Radwetter eines Tages (ForecastDayOut, §9/§11): Vorhersage + Fahrbarkeit.
// rating: "good" | "ok" | "bad"; score 0..100.
export interface ForecastDay {
  date: string;
  weather_code: number;
  temp_max_c: number | null;
  temp_min_c: number | null;
  precip_mm: number | null;
  wind_max_ms: number | null;
  score: number;
  rating: string;
  // An diesem Tag sperren Kalender-Termine das Fahren (§9). false ohne Kalender.
  calendar_busy: boolean;
}

// Ein Abzeichen (AchievementOut, §11): Wert, erreichte Stufe, Fortschritt.
// tier: null = noch nicht Bronze; "bronze"…"diamant". next_threshold: null bei
// Diamant (Wert laeuft weiter ohne Aufstieg). thresholds: alle 5 Stufengrenzen.
export interface Achievement {
  id: string;
  name: string;
  description: string;
  group: string;
  unit: string;
  value: number;
  tier: string | null;
  next_threshold: number | null;
  progress: number;
  thresholds: number[];
}

// Verdienter Kampagnen-Titel (§10 Typ 3) — stapelbar statt gestuft: `count` zählt,
// wie oft die Kampagne komplett geschafft wurde.
export interface CampaignTitle {
  campaign_id: string;
  campaign_title: string;
  title_reward: string;
  count: number;
  last_completed_at: string;
}

// --- Werkstatt: Verschleißzähler & Wartungs-Quests (Konzept 06.12.2026) ---

export type WearState = "ok" | "soon" | "due" | "overdue";
export type MaintenanceTask = "lube" | "check" | "service" | "inspect";
export type MaintenanceResult = "ok" | "worn_soon" | "replaced";
export type IntervalMetrics = { km?: number; hours?: number; months?: number };

export interface WorkshopTask {
  task: MaintenanceTask;
  state: WearState;
  share: number;
  km_driven: number;
  km_effective: number;
  km_gravel: number;
  km_rain: number;
  hours: number;
  days: number;
  interval: IntervalMetrics;
  catalog_interval: IntervalMetrics;
  effective: boolean;
  rain_triggered: boolean;
  quest: boolean;
  snoozed: boolean;
}

export interface MaintenanceEvent {
  id: number;
  task: MaintenanceTask;
  result: MaintenanceResult;
  done_at: string;
  note: string | null;
  was_due: boolean;
  gold_granted: number;
  undoable: boolean;
}

export interface WorkshopComponent {
  id: number;
  kind: string;
  /** Reifen/Beläge: vorn oder hinten; sonst null. */
  position: "front" | "rear" | null;
  label: string | null;
  safety: boolean;
  installed_at: string;
  start_offset_km: number;
  interval_overrides: Record<string, IntervalMetrics> | null;
  hidden: boolean;
  inventory_pending: boolean;
  worst_share: number;
  tasks: WorkshopTask[];
  events: MaintenanceEvent[];
  previous_lifetimes_km: number[];
}

/** Kettenschmierung je Rad (Werkstatt 28.12.2026); null = noch nicht angegeben (zählt wie Öl). */
export type ChainLube = "oil" | "drip_wax" | "hot_wax";

export interface Workshop {
  bike: {
    id: number;
    name: string;
    bike_type: string;
    is_ebike: boolean;
    archived: boolean;
    chain_lube: ChainLube | null;
  };
  chain_lubes: ChainLube[];
  total_km: number;
  due_count: number;
  top_shape: boolean;
  setup_pending: boolean;
  components: WorkshopComponent[];
  weekly_gold: number;
  weekly_gold_cap: number;
  /** Erinnerungen aufs Handy (iOS-/Android-App) an? */
  reminders_enabled: boolean;
}

export interface WorkshopQuest extends WorkshopTask {
  bike_id: number;
  bike_name: string;
  component_id: number;
  kind: string;
  position: "front" | "rear" | null;
  label: string | null;
  chain_lube: ChainLube | null;
  safety: boolean;
}

export interface WorkshopDue {
  quests: WorkshopQuest[];
  more: number;
  per_bike: { bike_id: number; due: number }[];
  inventory: { bike_id: number; bike_name: string; parts: number }[];
  weekly_gold: number;
  weekly_gold_cap: number;
}

export interface MaintenanceLogResult {
  event_id: number;
  gold: number;
  gold_before_cap: number;
  was_due: boolean;
  replaced_km: number | null;
  new_component_id: number | null;
  user_gold: number;
}

export interface RideWear {
  bike_id: number;
  km: number;
  chain_km_effective: number;
  rain_share: number;
  newly_due: {
    component_id: number;
    kind: string;
    position: "front" | "rear" | null;
    label: string | null;
    task: MaintenanceTask;
    chain_lube: ChainLube | null;
  }[];
}
