// Dünner fetch-Wrapper auf die Saddlequest-API (via Vite-Proxy unter /api).

import type {
  History,
  HistorySpan,
  LoginPayload,
  ProfileUpdate,
  Quests,
  RegisterPayload,
  Ride,
  Status,
  Track,
  User,
} from "./types";

const BASE = "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, init);
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      if (body.detail) {
        detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // Body war kein JSON — Statuszeile reicht.
    }
    throw new Error(detail);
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

// --- Eigene Daten (§15): alles an die Session gebunden, keine id in der URL ----
// Nach dem Ownership-Umbau (b/c) laufen alle Nutzer-Routen ueber /me; die
// Identitaet kommt aus dem Session-Cookie, nicht aus einem Pfad-Parameter.

export function getStatus(): Promise<Status> {
  return request<Status>("/me/status");
}

export function getQuests(): Promise<Quests> {
  return request<Quests>("/me/quests/today");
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

export function getHistory(span: HistorySpan): Promise<History> {
  return request<History>(`/me/history?span=${span}`);
}

// --- Profil & Konto aendern (§16) ---------------------------------------------

export function updateProfile(payload: ProfileUpdate): Promise<User> {
  return request<User>("/me/profile", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function updateEmail(email: string): Promise<User> {
  return request<User>("/me/email", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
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
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      if (body.detail) detail = typeof body.detail === "string" ? body.detail : detail;
    } catch {
      // kein JSON
    }
    throw new Error(detail);
  }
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

export function uploadRide(file: File, useOsm: boolean): Promise<Ride> {
  const form = new FormData();
  form.append("file", file);
  return request<Ride>(`/me/rides?use_osm=${useOsm}`, {
    method: "POST",
    body: form,
  });
}
