// Dünner fetch-Wrapper auf die Saddlequest-API (via Vite-Proxy unter /api).

import { translateStandalone } from "./i18n";
import { externalDownloadUrl } from "./lib/externalUrl";
import type { GoalKind, WorkoutFormat, WorkoutTarget,
  Achievement,
  AdminUser,
  Appearance,
  Areas,
  Bbox,
  Bike,
  BikeInput,
  CampaignsOverview,
  CampaignTitle,
  CharacterConfig,
  CharacterRegistry,
  CharacterState,
  Cosmetics,
  ForecastDay,
  DiscoveryResult,
  History,
  HistorySpan,
  LoginPayload,
  Poi,
  ProfileUpdate,
  Quests,
  RegisterPayload,
  ConsentPayload,
  Ride,
  MonthRef,
  Recap,
  Status,
  Track,
  User,
  VersionInfo,
  IntervalMetrics,
  MaintenanceLogResult,
  MaintenanceResult,
  ChainLube,
  MaintenanceTask,
  RideWear,
  Workshop,
  WorkshopDue,
} from "./types";

// Web: same-origin über nginx/Vite-Proxy (relativ "/api"). Native App (Capacitor):
// der CI-Build setzt VITE_API_BASE auf die öffentliche HTTPS-URL
// (https://saddlequest.de/api, Cloudflare Tunnel → Pi) — nie eine Pi-/Tailscale-
// Adresse oder einen Port. Default bleibt "/api", der Web-Build ändert sich also nicht.
const BASE = import.meta.env.VITE_API_BASE ?? "/api";

// Fehler-Detail des Backends → angezeigter Text. Neues Format (Block B):
// detail = { code, message, params } — der Code wird über errors.* übersetzt,
// der deutsche `message` bleibt Fallback. Altes Format (schlichter String) und
// Nicht-JSON-Body funktionieren unverändert weiter.
function detailToMessage(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "code" in detail) {
    const d = detail as { code: string; message?: string; params?: Record<string, string | number> };
    return translateStandalone(`errors.${d.code}`, d.params, d.message ?? fallback);
  }
  if (detail) return JSON.stringify(detail);
  return fallback;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, init);
  if (!response.ok) {
    const fallback = `${response.status} ${response.statusText}`;
    let message = fallback;
    try {
      const body = await response.json();
      if (body.detail) message = detailToMessage(body.detail, fallback);
    } catch {
      // Body war kein JSON — Statuszeile reicht.
    }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

// --- Konto & Anmeldung (§17) ---------------------------------------------------
// Die Session steckt in einem httponly-Cookie: same-origin (nginx bzw. Vite-Proxy)
// schickt es automatisch mit, ohne dass wir ein Token verwalten müssen.

export function register(payload: RegisterPayload): Promise<User> {
  return request<User>("/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function login(payload: LoginPayload): Promise<User> {
  return request<User>("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function logout(): Promise<void> {
  // 204 ohne Body -> nicht durch request() (das erwartet JSON).
  await fetch(`${BASE}/auth/logout`, { method: "POST" });
}

export function me(): Promise<User> {
  // Wirft bei 401 -> der Aufrufer deutet das als „nicht angemeldet".
  return request<User>("/auth/me");
}

// Merkt, dass der Nutzer das Willkommens-Tutorial gesehen hat (danach nicht mehr
// automatisch). Idempotent; gibt den aktualisierten Nutzer zurück.
export function markTutorialSeen(): Promise<User> {
  return request<User>("/me/tutorial-seen", { method: "POST" });
}

// Zustimmung zur aktuellen Fassung der Rechtstexte nachholen (Bestandskonten).
export function giveConsent(payload: ConsentPayload): Promise<User> {
  return request<User>("/me/consent", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

// Adresse des Datenexports (ZIP, Art. 15/20 DSGVO). Ein normaler Link-Download
// reicht im Browser: same-origin, das Session-Cookie geht automatisch mit.
export function exportUrl(): string {
  return `${BASE}/me/export`;
}

export async function deleteAccount(): Promise<void> {
  // Konto + alle Fahrten unwiderruflich loeschen (204 ohne Body).
  const response = await fetch(`${BASE}/auth/me`, { method: "DELETE" });
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
}

// „Passwort vergessen": Der Server antwortet IMMER gleich, egal ob es zu der
// Adresse ein Konto gibt. Sonst waere das Formular ein Verzeichnis, mit dem
// sich reihenweise pruefen liesse, wer hier angemeldet ist.
export async function requestPasswordReset(email: string): Promise<void> {
  const response = await fetch(`${BASE}/auth/password-reset`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
}

// "Nutzername vergessen" (§17): gleiche Anti-Enumeration wie requestPasswordReset.
export async function requestUsernameRecovery(email: string): Promise<void> {
  const response = await fetch(`${BASE}/auth/username-recovery`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
}

// Zweiter Schritt von "Passwort vergessen": Token aus dem Mail-Link einlösen,
// neues Passwort setzen. Meldet bei Erfolg direkt an (Session-Cookie).
export function confirmPasswordReset(token: string, newPassword: string): Promise<User> {
  return request<User>("/auth/password-reset/confirm", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, new_password: newPassword }),
  });
}

// Token aus der Bestätigungs-Mail einlösen (§17) — ohne Login-Zwang, der Link
// kommt oft in einem frischen Tab ohne Session-Cookie an.
export async function verifyEmail(token: string): Promise<void> {
  const response = await fetch(`${BASE}/auth/verify-email`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token }),
  });
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
}

// Bestätigungs-Mail erneut anfordern (verpasste/verspam-gefilterte erste Mail).
// Nur eingeloggt — die Adresse kommt aus der Session, nicht aus einer Eingabe.
export async function resendVerification(): Promise<void> {
  const response = await fetch(`${BASE}/auth/resend-verification`, { method: "POST" });
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
}

// --- Eigene Daten (§15): alles an die Session gebunden, keine id in der URL ----
// Nach dem Ownership-Umbau (b/c) laufen alle Nutzer-Routen ueber /me; die
// Identitaet kommt aus dem Session-Cookie, nicht aus einem Pfad-Parameter.

export function getStatus(): Promise<Status> {
  return request<Status>("/me/status");
}

// Build-Metadaten der laufenden Instanz (§21) — welche Version läuft hier?
export function getVersion(): Promise<VersionInfo> {
  return request<VersionInfo>("/version");
}

// Monats-Rückblick (§11). Ohne Argumente der jüngste Monat mit Fahrten.
export function getRecap(month?: MonthRef): Promise<Recap> {
  const q = month ? `?year=${month.year}&month=${month.month}` : "";
  return request<Recap>(`/me/recap${q}`);
}

// Optionale lat/lon = aktueller Standort (GPS-Knopf „ich fahre HIER"): Gelände
// und Wetter der Quests richten sich dann nach diesem Ort, nicht nach dem
// letzten Fahrort. Der Trainingsstand bleibt davon unberührt (§9).
export function getQuests(coords?: { lat: number; lon: number }): Promise<Quests> {
  const q = coords ? `?lat=${coords.lat}&lon=${coords.lon}` : "";
  return request<Quests>(`/me/quests/today${q}`);
}

// Tagesquest tauschen (kürzer/leichter/länger) oder mit "reset" zurück zum
// Vorschlag. Antwort = der komplette neue Quest-Stand.
export function swapQuest(
  kind: "shorter" | "easier" | "longer" | "reset",
  coords?: { lat: number; lon: number },
): Promise<Quests> {
  const q = coords ? `?lat=${coords.lat}&lon=${coords.lon}` : "";
  return request<Quests>(`/me/quests/today/swap${q}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind }),
  });
}

// Workout-Export (core/workout): Der Server baut die FIT-/ZWO-Datei der heutigen
// Quest und legt sie unter einem kurzlebigen Token ab. `title` = der angezeigte
// (übersetzte) Quest-Titel, `lang` = Sprache der Schrittnamen auf dem Gerät.
export function exportWorkout(
  format: WorkoutFormat,
  target: WorkoutTarget,
  title: string,
  lang: string,
): Promise<{ token: string; filename: string }> {
  return request<{ token: string; filename: string }>("/me/quests/today/workout", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ format, target, title, lang }),
  });
}

/** Download-URL eines bereitgelegten Workouts. Nativ im System-Browser (anderer
 *  Host, lib/externalUrl.ts), im Web relativ (same-origin). */
export function workoutDownloadUrl(token: string, native: boolean): string {
  if (native) return externalDownloadUrl("/workout/download", token);
  return `${BASE}/workout/download?t=${encodeURIComponent(token)}`;
}

// intervals.icu (Entscheidung 28.12.2026): Quest als geplantes Workout in den
// Trainingskalender; intervals.icu reicht sie an Garmin, Wahoo, Coros, Karoo … weiter.
export function connectIntervals(apiKey: string): Promise<{ connected: boolean; athlete?: string | null }> {
  return request("/me/intervals", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ api_key: apiKey }),
  });
}

export function disconnectIntervals(): Promise<{ connected: boolean }> {
  return request("/me/intervals", { method: "DELETE" });
}

export function pushWorkoutToIntervals(target: WorkoutTarget, title: string, lang: string): Promise<void> {
  return sendNoContent("/me/quests/today/intervals", "POST", { target, title, lang });
}

export function listRides(): Promise<Ride[]> {
  return request<Ride[]>("/me/rides");
}

// Verdichtete Zeitreihe einer Fahrt (Karte + Kurven, §3). Eigener Endpoint,
// weil der Blob nicht bei jeder Fahrtenliste mitkommen soll — nur die
// Detailansicht holt ihn. available=false bei Bestandsfahrten ohne Track.
export function getTrack(rideId: number): Promise<Track> {
  return request<Track>(`/me/rides/${rideId}/track`);
}

/** Belohnungs-Karte einer Fahrt (§8/§9): XP verdient + Mana verbraucht. */
export interface RideReward {
  xp_earned: number;
  effort_score: number | null;
  xp_capped: boolean;
  mana_before: number; // 0..1
  mana_after: number; // 0..1
  level: number;
  leveled_up: boolean;
}

export function getRideReward(rideId: number): Promise<RideReward> {
  return request<RideReward>(`/me/rides/${rideId}/reward`);
}

export function getHistory(span: HistorySpan): Promise<History> {
  return request<History>(`/me/history?span=${span}`);
}

// --- Community: Freunde (§20 Social-Layer) ------------------------------------
// Privacy-first: kein Nutzer-Verzeichnis — man findet einander NUR über den
// teilbaren Freundes-Code, Freundschaft ist immer beidseitig gewollt (Anfrage →
// Bestätigung). Alles an die Session gebunden, keine fremde id in der URL.

/** Ein Fahrer in der Freundesliste — bewusst minimal (Beziehungs-ID + Name). */
export interface FriendItem {
  friendship_id: number; // Adresse für Bestätigen/Entfernen
  id: number; // Nutzer-ID des ANDEREN
  name: string;
}

/** Eine offene Anfrage (eingehend oder ausgehend). */
export interface FriendRequestItem extends FriendItem {
  created_at: string; // ISO, UTC-markiert
}

/** Die Freundes-Seite in einem Abruf: Freunde + offene Anfragen beidseitig. */
export interface FriendsOverview {
  friends: FriendItem[];
  incoming: FriendRequestItem[]; // andere warten auf MEINE Bestätigung
  outgoing: FriendRequestItem[]; // ich warte auf ihre
}

/** Ergebnis einer gestellten Anfrage: „requested" oder sofort „accepted". */
export interface SendFriendRequestResult {
  status: "requested" | "accepted";
  name: string;
}

// Der Freundes-Code ist bewusst FIX (Entscheidung 23.09.2026): jeder Spieler
// behält denselben Code dauerhaft, darum gibt es keine Rotation mehr.
export function getFriendCode(): Promise<{ code: string }> {
  return request<{ code: string }>("/me/friend-code");
}

export function getFriends(): Promise<FriendsOverview> {
  return request<FriendsOverview>("/me/friends");
}

export function sendFriendRequest(code: string): Promise<SendFriendRequestResult> {
  return request<SendFriendRequestResult>("/me/friends/requests", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code }),
  });
}

export function acceptFriendRequest(friendshipId: number): Promise<FriendsOverview> {
  return request<FriendsOverview>(`/me/friends/requests/${friendshipId}/accept`, {
    method: "POST",
  });
}

export function removeFriendship(friendshipId: number): Promise<FriendsOverview> {
  return request<FriendsOverview>(`/me/friends/${friendshipId}`, { method: "DELETE" });
}

// --- Statistik-Sichtbarkeit + Freund-Statistiken (§20 Schritt 2) --------------
// Jeder steuert selbst, was bestätigte Freunde sehen — pro Kategorie. Sichtbar
// wird immer nur, was der ANDERE freigegeben hat.

/** Sichtbarkeit je Kategorie (profile/activity/exploration/badges/capacity). */
export type StatsVisibility = Record<string, boolean>;

/** Statistik eines Freundes: jede Kategorie ist null, wenn nicht freigegeben. */
export interface FriendStats {
  id: number;
  name: string;
  profile: {
    level: number;
    form_stufe: string | null;
    form_division: number | null;
    focus: string | null;
    is_ebike: boolean;
  } | null;
  activity: {
    week_distance_km: number;
    week_ascent_m: number;
    week_ride_count: number;
    streak_days: number;
  } | null;
  exploration: { explored_area_count: number; discovered_poi_count: number } | null;
  // Die VOLLE Abzeichen-Liste (wie /me/achievements) — das Profil rendert sie 1:1.
  badges: Achievement[] | null;
  capacity: { ftp_w: number | null; wkg_age_graded: number | null } | null;
}

export function getStatsVisibility(): Promise<{ visibility: StatsVisibility }> {
  return request<{ visibility: StatsVisibility }>("/me/stats-visibility");
}

export function setStatsVisibility(
  visibility: StatsVisibility,
): Promise<{ visibility: StatsVisibility }> {
  return request<{ visibility: StatsVisibility }>("/me/stats-visibility", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ visibility }),
  });
}

// --- Home-Bildschirm-Widget (Opt-in-Feed, 17.12.2026) ---------------------------
export interface WidgetSettings {
  enabled: boolean;
  username: string | null;
  has_portrait: boolean;
}

export function getWidgetSettings(): Promise<WidgetSettings> {
  return request<WidgetSettings>("/me/widget");
}

export function setWidgetEnabled(enabled: boolean): Promise<WidgetSettings> {
  return request<WidgetSettings>("/me/widget", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled }),
  });
}

export function uploadWidgetPortrait(png: Blob): Promise<WidgetSettings> {
  return request<WidgetSettings>("/me/widget/portrait", {
    method: "PUT",
    headers: { "Content-Type": "image/png" },
    body: png,
  });
}

export function getFriendStats(userId: number): Promise<FriendStats> {
  return request<FriendStats>(`/me/friends/${userId}/stats`);
}

// --- Geplante gemeinsame Ausfahrten (§20 Schritt 3) ---------------------------
// Treffpunkt + Termin + Zusagen. Öffentlich = über die grobe Region auffindbar,
// privat = nur eingeladene Freunde.

export type RideVisibility = "public" | "private";
export type RideRole = "organizer" | "joined" | "invited" | "none";

export interface RideAttendee {
  id: number;
  name: string;
}

export interface PlannedRide {
  id: number;
  title: string;
  note: string | null;
  meetup_lat: number;
  meetup_lon: number;
  meetup_name: string;
  start_time: string; // ISO, UTC-markiert
  visibility: RideVisibility;
  distance_km: number | null;
  organizer: RideAttendee;
  attendees: RideAttendee[]; // Organisator + Zusagen
  attendee_count: number;
  invited_count: number;
  my_role: RideRole;
}

export interface MyPlannedRides {
  organizing: PlannedRide[];
  joined: PlannedRide[];
  invited: PlannedRide[];
}

export interface PlannedRideCreate {
  title: string;
  note?: string | null;
  meetup_lat: number;
  meetup_lon: number;
  meetup_name: string;
  start_time: string; // ISO mit Zeitzone
  visibility: RideVisibility;
  distance_km?: number | null;
  invite_user_ids?: number[];
}

export function createPlannedRide(payload: PlannedRideCreate): Promise<PlannedRide> {
  return request<PlannedRide>("/me/planned-rides", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function getMyPlannedRides(): Promise<MyPlannedRides> {
  return request<MyPlannedRides>("/me/planned-rides");
}

export function discoverPlannedRides(lat: number, lon: number): Promise<PlannedRide[]> {
  return request<PlannedRide[]>(`/me/planned-rides/discover?lat=${lat}&lon=${lon}`);
}

export function joinPlannedRide(rideId: number): Promise<PlannedRide> {
  return request<PlannedRide>(`/me/planned-rides/${rideId}/join`, { method: "POST" });
}

// 204 ohne Body → nicht durch request() (das erwartet JSON).
export async function leavePlannedRide(rideId: number): Promise<void> {
  const r = await fetch(`${BASE}/me/planned-rides/${rideId}/leave`, { method: "POST" });
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
}

export async function deletePlannedRide(rideId: number): Promise<void> {
  const r = await fetch(`${BASE}/me/planned-rides/${rideId}`, { method: "DELETE" });
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
}

// --- Profil & Konto aendern (§16) ---------------------------------------------

export function updateProfile(payload: ProfileUpdate): Promise<User> {
  return request<User>("/me/profile", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function updateEmail(email: string, currentPassword: string): Promise<User> {
  return request<User>("/me/email", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, current_password: currentPassword }),
  });
}

// 204 ohne Body -> nicht durch request() (das erwartet JSON).
export async function updatePassword(
  currentPassword: string,
  newPassword: string,
): Promise<void> {
  const response = await fetch(`${BASE}/me/password`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  });
  if (!response.ok) {
    const fallback = `${response.status} ${response.statusText}`;
    let message = fallback;
    try {
      const body = await response.json();
      if (body.detail) message = detailToMessage(body.detail, fallback);
    } catch {
      // kein JSON
    }
    throw new Error(message);
  }
}

// Wöchentliche Verfügbarkeit setzen (§9): 7 Flags Mo…So.
export function setAvailability(days: boolean[]): Promise<{ days: boolean[] }> {
  return request<{ days: boolean[] }>("/me/availability", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ days }),
  });
}

// Kalender per ICS-Adresse verbinden (§9). Der Server prüft die Adresse sofort
// (abrufbar + lesbar); bei Fehler wirft request() mit dem Klartext des Servers.
// Die geheime URL selbst bekommt der Client danach nie wieder zu sehen.
export function connectCalendar(ics_url: string): Promise<{ connected: boolean }> {
  return request<{ connected: boolean }>("/me/calendar", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ics_url }),
  });
}

// Kalender trennen (§9): die Empfehlung ignoriert Termine danach wieder.
export function disconnectCalendar(): Promise<{ connected: boolean }> {
  return request<{ connected: boolean }>("/me/calendar", { method: "DELETE" });
}

// --- Kampagnen / Story-Bögen (§10 Typ 3) --------------------------------------

// Übersicht: aktiver Stand (wird serverseitig fortgeschrieben), Katalog,
// Vorschlag, Chronik.
export function getCampaigns(): Promise<CampaignsOverview> {
  return request<CampaignsOverview>("/me/campaigns");
}

// Kampagne starten oder wechseln. Achtung: ein Wechsel VERWIRFT den Fortschritt
// der laufenden Kampagne — die UI warnt davor.
export function startCampaign(campaignId: string): Promise<CampaignsOverview> {
  return request<CampaignsOverview>("/me/campaigns/active", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ campaign_id: campaignId }),
  });
}

// Laufende Kampagne abbrechen — Fortschritt verfällt, kein Chronik-Eintrag.
export function abandonCampaign(): Promise<CampaignsOverview> {
  return request<CampaignsOverview>("/me/campaigns/active", { method: "DELETE" });
}

export function setFocus(focus: string | null): Promise<User> {
  return request<User>("/me/focus", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ focus }),
  });
}

export function setRideRpe(rideId: number, rpe: number): Promise<Ride> {
  return request<Ride>(`/me/rides/${rideId}/rpe`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rpe }),
  });
}

// Nachträgliche Korrektur: GPS-Höhensprünge glätten; Höhenmeter und (bei reiner
// GPS-Physik) Watt/Effort werden neu gerechnet. Wiederholbar — der Server geht
// immer von der gesicherten Rohhöhe aus.
export function recomputeRideElevation(rideId: number): Promise<Ride> {
  return request<Ride>(`/me/rides/${rideId}/elevation/recompute`, { method: "POST" });
}

// Fahrt löschen (204 ohne Body, darum nicht über request()).
export async function deleteRide(rideId: number): Promise<void> {
  const r = await fetch(`${BASE}/me/rides/${rideId}`, { method: "DELETE" });
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
}

export function uploadRide(
  file: File,
  useOsm: boolean,
  bikeId?: number | null,
  indoor = false,
): Promise<Ride> {
  const form = new FormData();
  form.append("file", file);
  // Das Rad aus dem Stall (§13): bestimmt Physik + E-Bike-Liga der Fahrt. Ohne
  // Angabe nimmt der Server das Standard-Rad.
  const bikeParam = bikeId != null ? `&bike_id=${bikeId}` : "";
  // use_weather=true: fuer die Wetter-Achievements holt der Server beim Upload
  // das historische Wetter der Fahrt (best-effort, §11).
  // indoor=true: Heimtrainer-Fahrt (Zwift & Co.) — zählt fürs Training, deckt
  // aber nichts auf der Karte auf. Zwift-FITs und Dateien ohne GPS erkennt der
  // Server auch ohne den Schalter.
  const indoorParam = indoor ? "&indoor=true" : "";
  return request<Ride>(
    `/me/rides?use_osm=${useOsm}&use_weather=true${bikeParam}${indoorParam}`,
    { method: "POST", body: form },
  );
}

// --- Der Stall (§13): mehrere Räder je Nutzer ---------------------------------

export function listBikes(): Promise<Bike[]> {
  return request<Bike[]>("/me/bikes");
}

// Rad-Umbau speichern ({fach: item_id}); fehlende Fächer setzt der Server auf Standard.
export function setBikeLook(bikeId: number, look: Record<string, string>): Promise<Bike> {
  return request<Bike>(`/me/bikes/${bikeId}/look`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ look }),
  });
}

export function createBike(payload: BikeInput): Promise<Bike> {
  return request<Bike>("/me/bikes", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function updateBike(bikeId: number, payload: BikeInput): Promise<Bike> {
  return request<Bike>(`/me/bikes/${bikeId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

// 204 ohne Body -> eigener fetch (request() erwartet JSON).
export async function deleteBike(bikeId: number): Promise<void> {
  const response = await fetch(`${BASE}/me/bikes/${bikeId}`, { method: "DELETE" });
  if (!response.ok) {
    const fallback = `${response.status} ${response.statusText}`;
    let message = fallback;
    try {
      const body = await response.json();
      if (body.detail) message = detailToMessage(body.detail, fallback);
    } catch {
      // kein JSON
    }
    throw new Error(message);
  }
}

// --- POI-Erkundung / Entdecker-Karte (§10.1) ----------------------------------

// POIs im Kartenausschnitt. Der Server lädt fehlende Kacheln aus OSM nach und
// maskiert unentdeckte Namen (Fog of War) — hier reicht die Bounding-Box.
export function listPois(bbox: Bbox): Promise<Poi[]> {
  const q = new URLSearchParams({
    south: String(bbox.south),
    west: String(bbox.west),
    north: String(bbox.north),
    east: String(bbox.east),
  });
  return request<Poi[]>(`/me/pois?${q.toString()}`);
}

// Live-Check-in: eigene Position (+ Genauigkeit) und ein Foto hochladen. Der
// Server prüft die Nähe selbst und antwortet mit within/reason/distance.
export function discoverPoi(
  poiId: number,
  data: { lat: number; lon: number; accuracy: number | null; photo: File | null },
): Promise<DiscoveryResult> {
  const form = new FormData();
  form.append("lat", String(data.lat));
  form.append("lon", String(data.lon));
  if (data.accuracy !== null) form.append("accuracy", String(data.accuracy));
  if (data.photo) form.append("photo", data.photo);
  return request<DiscoveryResult>(`/me/pois/${poiId}/discover`, { method: "POST", body: form });
}

// Einen eigenen POI anlegen (hybride Quelle, §10.1).
export function createPoi(payload: {
  category: string;
  name: string | null;
  latitude_deg: number;
  longitude_deg: number;
}): Promise<Poi> {
  return request<Poi>("/me/pois", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

// URL des eigenen Trophäen-Fotos (same-origin, Cookie geht automatisch mit).
export function poiPhotoUrl(poiId: number): string {
  return `${BASE}/me/pois/${poiId}/photo`;
}

// --- Erkundungs-Felder / graue Karte (§10.1) ----------------------------------

// Aufgedeckte Felder im Kartenausschnitt (fürs Grau-Legen über den Rest).
export function listAreas(bbox: Bbox): Promise<Areas> {
  const q = new URLSearchParams({
    south: String(bbox.south),
    west: String(bbox.west),
    north: String(bbox.north),
    east: String(bbox.east),
  });
  return request<Areas>(`/me/areas?${q.toString()}`);
}

// Felder deckt man ausschließlich übers Fahren auf (uploadRide) — es gibt
// bewusst keinen Live-„Feld aufdecken"-Aufruf.

// --- Automatische Quest-Routen (§10.2) ----------------------------------------

export interface RouteSuggestRequest {
  start_lat: number;
  start_lon: number;
  // Genau EINER von beiden: Ziel-Dauer [min] ODER Ziel-Distanz [km] (km gewinnt).
  minutes?: number;
  target_km?: number;
  intensity?: "easy" | "moderate" | "hard";
}

export interface RouteSuggestion {
  coords: [number, number][]; // [lat, lon]
  length_km: number;
  duration_min: number;
  target_km: number;
  poi_count: number;
  unexplored_count?: number; // angesteuerte Neuland-Felder (Bias unerkundetes Terrain)
  gpx: string;
}

/** Automatische Route zu einer Quest vorschlagen. Wirft mit Klartext, wenn die
 * Routing-Engine aus ist (503) oder keine Route zustande kommt (502). */
export function suggestRoute(payload: RouteSuggestRequest): Promise<RouteSuggestion> {
  return request<RouteSuggestion>("/me/routes/suggest", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ intensity: "easy", ...payload }),
  });
}

export interface GeoResult {
  name: string;
  label: string;
  lat: number;
  lon: number;
}

/** Ortssuche (Navigation): Text → Kandidaten, optional in Standortnähe. */
export function geocode(q: string, near?: { lat: number; lon: number }): Promise<GeoResult[]> {
  const params = new URLSearchParams({ q });
  if (near) {
    params.set("lat", String(near.lat));
    params.set("lon", String(near.lon));
  }
  return request<GeoResult[]>(`/me/geocode?${params.toString()}`);
}

export interface NavRoute {
  coords: [number, number][]; // [lat, lon]
  length_km: number;
  duration_min: number;
  dest_name: string;
  gpx: string;
}

/** Navigations-Route von Start zu einem gewählten Ziel. */
export function routeTo(payload: {
  start_lat: number;
  start_lon: number;
  dest_lat: number;
  dest_lon: number;
  dest_name?: string;
}): Promise<NavRoute> {
  return request<NavRoute>("/me/routes/to", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

// --- In-App-Updater (Android-Stufe 3) -----------------------------------------

/** Antwort des Update-Checks. `available` = neuere, installierbare APK vorhanden;
 *  dann trägt `token` den kurzlebigen Download-Schlüssel (Download läuft über den
 *  Pi, siehe appDownloadUrl). */
export interface AppUpdate {
  available: boolean;
  latest?: string | null;
  notes?: string | null;
  token?: string | null;
  apk_name?: string | null;
}

/** Prüft am Pi, ob es eine neuere App-Version gibt (nur nativ sinnvoll). */
export function getAppUpdate(current: string): Promise<AppUpdate> {
  return request<AppUpdate>(`/me/app/update?current=${encodeURIComponent(current)}`);
}

/** Absolute Download-URL der APK über den Pi — auf einem anderen Host als die App,
 *  damit Capacitor sie im SYSTEM-Browser öffnet (lib/externalUrl.ts) und Android
 *  die Datei lädt und installiert. */
export function appDownloadUrl(token: string): string {
  return externalDownloadUrl("/app/download", token);
}

// GPX-Export (§10.2): den im Client erzeugten GPX auf dem Server hinterlegen und
// einen kurzlebigen Download-Token holen. Die native App öffnet die zugehörige
// URL im System-Browser (der WebView kann Blob-Downloads nicht speichern).
export function storeGpx(gpx: string, name: string): Promise<{ token: string }> {
  return request<{ token: string }>("/me/gpx", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ gpx, name }),
  });
}

export function gpxDownloadUrl(token: string): string {
  return externalDownloadUrl("/gpx/download", token);
}

// --- Achievements / Abzeichen (§11) -------------------------------------------

export function listAchievements(): Promise<Achievement[]> {
  return request<Achievement[]>("/me/achievements");
}

// Verdiente Kampagnen-Titel (§10 Typ 3) — stapelbar, eine Zeile je Kampagne.
export function listCampaignTitles(): Promise<CampaignTitle[]> {
  return request<CampaignTitle[]>("/me/campaign-titles");
}

// Radwetter der naechsten Tage im Fahrgebiet (§9/§11). Optionale coords =
// aktueller Standort (GPS-Knopf), damit die Vorhersage demselben Ort folgt
// wie die Quests statt dem letzten Fahrort.
export function getForecast(days = 7, coords?: { lat: number; lon: number }): Promise<ForecastDay[]> {
  const loc = coords ? `&lat=${coords.lat}&lon=${coords.lon}` : "";
  return request<ForecastDay[]>(`/me/weather/forecast?days=${days}${loc}`);
}

// Wetter fuer bestehende Fahrten mit Track nachladen (rueckwirkend, §11).
export function backfillWeather(): Promise<{ updated: number; skipped: number }> {
  return request<{ updated: number; skipped: number }>("/me/achievements/backfill-weather", {
    method: "POST",
  });
}

// --- Interne Verwaltung (/door) -----------------------------------------------
// Bewusst nicht unter /admin. Alle Aufrufe sind admin-only; ein Nicht-Admin
// bekommt vom Server 404 (die Verwaltung soll für Unbefugte nicht als vorhanden
// erkennbar sein). Passwörter kann sie nicht anzeigen, nur zurücksetzen.

export function adminListUsers(): Promise<AdminUser[]> {
  return request<AdminUser[]>("/door/users");
}

// Setzt ein Einweg-Passwort und meldet den Nutzer überall ab. Der Klartext kommt
// EINMALIG zurück — danach gibt es keinen Weg, ihn erneut zu sehen.
export function adminResetPassword(userId: number): Promise<{ temporary_password: string }> {
  return request<{ temporary_password: string }>(`/door/users/${userId}/reset-password`, {
    method: "POST",
  });
}

// Fremdes Konto löschen (unwiderruflich). 204 ohne Body -> eigener fetch.
export async function adminDeleteUser(userId: number): Promise<void> {
  const response = await fetch(`${BASE}/door/users/${userId}`, { method: "DELETE" });
  if (!response.ok) {
    const fallback = `${response.status} ${response.statusText}`;
    let message = fallback;
    try {
      const body = await response.json();
      if (body.detail) message = detailToMessage(body.detail, fallback);
    } catch {
      // kein JSON
    }
    throw new Error(message);
  }
}

// Gold vergeben (§11): amount wird ADDIERT (darf negativ sein), Ergebnis nie < 0.
export function adminGrantGold(userId: number, amount: number): Promise<{ id: number; gold: number }> {
  return request<{ id: number; gold: number }>(`/door/users/${userId}/gold`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ amount }),
  });
}

// --- Aussehen der Figur (§ docs/charakter.md) ---------------------------------
// Reine Ausdrucks-Ökonomie: gewählte Kosmetik, nie ein Vorteil. Die Grafik pro
// Slot kommt später (Designer); Modell + Endpunkte stehen schon.

export function getAppearance(): Promise<Appearance> {
  return request<Appearance>("/me/appearance");
}

export function setAppearance(slots: Appearance["slots"]): Promise<Appearance> {
  return request<Appearance>("/me/appearance", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slots }),
  });
}

// Kosmetik-Katalog mit Besitz-/Sperr-Status (frei/erspielbar/kaufbar).
export function getCosmetics(): Promise<Cosmetics> {
  return request<Cosmetics>("/me/cosmetics");
}

// Ein Gold-Teil kaufen. Gibt den neuen Gold-Stand + die Besitz-Liste zurück.
export function buyCosmetic(itemId: string): Promise<{ gold: number; unlocked: string[] }> {
  return request<{ gold: number; unlocked: string[] }>(`/me/cosmetics/${itemId}/buy`, {
    method: "POST",
  });
}

// --- Charakter-Identität (§ character.py, Creator 2D v1.0) --------------------
// Die kostenlose Identitäts-Schicht. Registry (statisch) + gespeicherter Stand.

export function getCharacterRegistry(): Promise<CharacterRegistry> {
  return request<CharacterRegistry>("/me/character/registry");
}

export function getCharacter(): Promise<CharacterState> {
  return request<CharacterState>("/me/character");
}

export function setCharacter(config: CharacterConfig): Promise<CharacterState> {
  return request<CharacterState>("/me/character", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ config }),
  });
}

// --- Werkstatt (Konzept 06.12.2026) --------------------------------------------

async function sendNoContent(path: string, method: string, payload?: unknown): Promise<void> {
  const response = await fetch(`${BASE}${path}`, {
    method,
    headers: payload !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: payload !== undefined ? JSON.stringify(payload) : undefined,
  });
  if (!response.ok) {
    const fallback = `${response.status} ${response.statusText}`;
    let message = fallback;
    try {
      const body = await response.json();
      if (body.detail) message = detailToMessage(body.detail, fallback);
    } catch {
      // kein JSON
    }
    throw new Error(message);
  }
}

export function getWorkshop(bikeId: number): Promise<Workshop> {
  return request<Workshop>(`/me/bikes/${bikeId}/workshop`);
}

export function getWorkshopDue(): Promise<WorkshopDue> {
  return request<WorkshopDue>("/me/workshop/due");
}

export function logMaintenance(
  componentId: number,
  payload: { task: MaintenanceTask; result: MaintenanceResult; note?: string; new_label?: string; done_at?: string },
): Promise<MaintenanceLogResult> {
  return request<MaintenanceLogResult>(`/me/components/${componentId}/events`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function undoMaintenance(eventId: number): Promise<void> {
  return sendNoContent(`/me/maintenance-events/${eventId}`, "DELETE");
}

export function updateComponent(
  componentId: number,
  payload: {
    label?: string;
    interval_overrides?: Record<string, IntervalMetrics>;
    reset_intervals?: boolean;
    hidden?: boolean;
    start_offset_km?: number;
    snooze_task?: MaintenanceTask;
  },
): Promise<void> {
  return sendNoContent(`/me/components/${componentId}`, "PATCH", payload);
}

export function addComponent(
  bikeId: number,
  payload: { kind?: string; label?: string; interval_km?: number; interval_months?: number },
): Promise<{ id: number }> {
  return request<{ id: number }>(`/me/bikes/${bikeId}/components`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

/** Werkstatt-Erinnerungen aufs Handy an/aus (die Apps fragen sie selbst ab). */
export function setWorkshopReminders(enabled: boolean): Promise<void> {
  return sendNoContent("/me/workshop/reminders", "PUT", { enabled });
}

export function setChainLube(bikeId: number, chainLube: ChainLube | null): Promise<void> {
  return sendNoContent(`/me/bikes/${bikeId}/workshop/chain-lube`, "PUT", { chain_lube: chainLube });
}

export function setupWorkshop(
  bikeId: number,
  entries: { component_id: number; state: "new" | "km" | "unknown" | "absent"; km?: number }[],
): Promise<void> {
  return sendNoContent(`/me/bikes/${bikeId}/workshop/setup`, "POST", { entries });
}

export function getRideWear(rideId: number): Promise<RideWear | null> {
  return request<RideWear | null>(`/me/rides/${rideId}/wear`);
}

// --- Saisonziel + Zeitbudget (core/season_goal) --------------------------------

export function setGoal(goal: { name: string; date: string; kind: GoalKind }): Promise<void> {
  return sendNoContent("/me/goal", "PUT", goal);
}

export function deleteGoal(): Promise<void> {
  return sendNoContent("/me/goal", "DELETE");
}

export function setWeeklyHours(hours: number | null): Promise<void> {
  return sendNoContent("/me/weekly-hours", "PUT", { hours });
}
