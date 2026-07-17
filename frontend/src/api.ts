// Dünner fetch-Wrapper auf die Saddlequest-API (via Vite-Proxy unter /api).

import type { History, HistorySpan, NewUser, Quests, Ride, Status, User } from "./types";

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

export function createUser(payload: NewUser): Promise<User> {
  return request<User>("/users", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function getUser(id: number): Promise<User> {
  return request<User>(`/users/${id}`);
}

export function getStatus(id: number): Promise<Status> {
  return request<Status>(`/users/${id}/status`);
}

export function getQuests(id: number): Promise<Quests> {
  return request<Quests>(`/users/${id}/quests/today`);
}

export function listRides(id: number): Promise<Ride[]> {
  return request<Ride[]>(`/users/${id}/rides`);
}

export function getHistory(id: number, span: HistorySpan): Promise<History> {
  return request<History>(`/users/${id}/history?span=${span}`);
}

export function setFocus(userId: number, focus: string | null): Promise<User> {
  return request<User>(`/users/${userId}/focus`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ focus }),
  });
}

export function setRideRpe(userId: number, rideId: number, rpe: number): Promise<Ride> {
  return request<Ride>(`/users/${userId}/rides/${rideId}/rpe`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rpe }),
  });
}

export function uploadRide(id: number, file: File, useOsm: boolean): Promise<Ride> {
  const form = new FormData();
  form.append("file", file);
  return request<Ride>(`/users/${id}/rides?use_osm=${useOsm}`, {
    method: "POST",
    body: form,
  });
}
