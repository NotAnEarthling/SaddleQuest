// Interne Verwaltung (/door) — nur für Admins.
//
// Bewusst NICHT unter /admin und bewusst nicht im Menü verlinkt: Die Seite ist
// intern (der Betreiber tippt die Adresse direkt). Sichtbarkeit ist aber KEINE
// Sicherheit — die eigentliche Absicherung ist der Server, der jeden /door-Aufruf
// gegen die Admin-Allowlist prüft (require_admin) und Unbefugten 404 gibt. Dieser
// Guard hier verhindert nur, dass ein Nicht-Admin eine leere Seite sieht.
//
// Bewusst ohne i18n (deutsch fest): ein Werkzeug für den Betreiber, kein
// Produkt-Screen. Passwörter kann diese Seite nicht anzeigen (sie liegen nur als
// Hash vor) — nur zurücksetzen; das Einweg-Passwort erscheint danach EINMALIG.

import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import * as api from "../api";
import { useCurrentUser } from "../hooks/useAuth";
import type { AdminUser } from "../types";

interface ResetInfo {
  user: AdminUser;
  password: string;
}

export default function Door() {
  const me = useCurrentUser();
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [reset, setReset] = useState<ResetInfo | null>(null);
  const [copied, setCopied] = useState(false);

  async function load() {
    setError(null);
    try {
      setUsers(await api.adminListUsers());
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setUsers([]);
    }
  }

  // Alle Hooks laufen vor dem Guard-Return (Rules of Hooks). Für Nicht-Admins
  // wird gar nicht erst geladen — der Guard darunter leitet sie weg.
  useEffect(() => {
    if (me.is_admin) void load();
  }, [me.is_admin]);

  // Nicht-Admins haben hier nichts zu suchen. Der Server würde ohnehin 404
  // liefern; das erspart nur die leere Anfrage.
  if (!me.is_admin) return <Navigate to="/dashboard" replace />;

  async function handleReset(user: AdminUser) {
    if (
      !window.confirm(
        `Passwort von „${user.name}" (${user.email ?? user.username ?? "?"}) zurücksetzen?\n\n` +
          "Der Nutzer wird überall abgemeldet und braucht danach das neue Einweg-Passwort.",
      )
    )
      return;
    setBusyId(user.id);
    setError(null);
    setCopied(false);
    try {
      const { temporary_password } = await api.adminResetPassword(user.id);
      setReset({ user, password: temporary_password });
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusyId(null);
    }
  }

  async function handleDelete(user: AdminUser) {
    if (
      !window.confirm(
        `Konto von „${user.name}" (${user.email ?? user.username ?? "?"}) UNWIDERRUFLICH löschen?\n\n` +
          "Alle Fahrten und Daten dieses Nutzers werden entfernt. Das lässt sich nicht rückgängig machen.",
      )
    )
      return;
    setBusyId(user.id);
    setError(null);
    try {
      await api.adminDeleteUser(user.id);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusyId(null);
    }
  }

  async function handleGrantGold(user: AdminUser) {
    const input = window.prompt(
      `Gold für „${user.name}" (aktuell ${user.gold}). Betrag eingeben (negativ zieht ab):`,
      "100",
    );
    if (input === null) return;
    const amount = Number.parseInt(input, 10);
    if (Number.isNaN(amount)) {
      setError("Ungültiger Betrag.");
      return;
    }
    setBusyId(user.id);
    setError(null);
    try {
      const { gold } = await api.adminGrantGold(user.id, amount);
      setUsers((prev) => (prev ? prev.map((u) => (u.id === user.id ? { ...u, gold } : u)) : prev));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusyId(null);
    }
  }

  async function copyPassword() {
    if (!reset) return;
    try {
      await navigator.clipboard.writeText(reset.password);
      setCopied(true);
    } catch {
      // Zwischenablage nicht verfügbar — der Wert steht ja sichtbar da.
    }
  }

  return (
    <section className="card sq-settings">
      <div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>🚪 Verwaltung</div>
        <div style={{ color: "var(--color-neutral-700)", marginTop: 4 }}>
          Interne Nutzer-Verwaltung. Passwörter lassen sich nicht anzeigen (nur als
          Hash gespeichert), nur zurücksetzen.
        </div>
      </div>

      {error && <p className="error">{error}</p>}

      {/* Einmalige Anzeige des Einweg-Passworts nach einem Reset. */}
      {reset && (
        <div
          className="card"
          style={{ borderColor: "var(--accent)", background: "var(--color-surface-2, transparent)" }}
        >
          <h3 style={{ marginTop: 0 }}>Einweg-Passwort für „{reset.user.name}"</h3>
          <p className="reason" style={{ marginTop: 0 }}>
            Gib es dem Nutzer weiter — er meldet sich damit an und ändert es sofort
            selbst (Einstellungen → Passwort). Es wird nur <b>jetzt</b> angezeigt.
          </p>
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <code
              style={{
                fontSize: 20,
                fontFamily: "var(--font-mono, monospace)",
                padding: "6px 12px",
                borderRadius: 8,
                background: "rgba(0,0,0,0.06)",
                userSelect: "all",
              }}
            >
              {reset.password}
            </code>
            <button type="button" className="btn btn-secondary" onClick={() => void copyPassword()}>
              {copied ? "Kopiert ✓" : "Kopieren"}
            </button>
            <button type="button" className="btn btn-ghost" onClick={() => setReset(null)}>
              Schließen
            </button>
          </div>
        </div>
      )}

      {users === null ? (
        <p className="reason">Lade…</p>
      ) : users.length === 0 && !error ? (
        <p className="reason">Keine Nutzer.</p>
      ) : (
        <div style={{ overflowX: "auto" }}>
          <table className="sq-admin-table" style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead>
              <tr style={{ textAlign: "left", borderBottom: "1px solid var(--color-neutral-300)" }}>
                <th style={{ padding: "8px 10px" }}>Name</th>
                <th style={{ padding: "8px 10px" }}>E-Mail</th>
                <th style={{ padding: "8px 10px" }}>Nutzername</th>
                <th style={{ padding: "8px 10px", textAlign: "right" }}>Fahrten</th>
                <th style={{ padding: "8px 10px", textAlign: "right" }}>Gold</th>
                <th style={{ padding: "8px 10px" }}>Angelegt</th>
                <th style={{ padding: "8px 10px" }}>Aktionen</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => {
                const self = u.id === me.id;
                return (
                  <tr key={u.id} style={{ borderBottom: "1px solid var(--color-neutral-200)" }}>
                    <td style={{ padding: "8px 10px" }}>
                      {u.name}
                      {u.is_admin && (
                        <span
                          title="Admin"
                          style={{ marginLeft: 6, fontSize: 12, opacity: 0.8 }}
                        >
                          🛡️
                        </span>
                      )}
                    </td>
                    <td style={{ padding: "8px 10px" }}>{u.email ?? "—"}</td>
                    <td style={{ padding: "8px 10px" }}>{u.username ?? "—"}</td>
                    <td style={{ padding: "8px 10px", textAlign: "right" }}>{u.ride_count}</td>
                    <td style={{ padding: "8px 10px", textAlign: "right" }}>🪙 {u.gold}</td>
                    <td style={{ padding: "8px 10px" }}>
                      {u.created_at ? new Date(u.created_at).toLocaleDateString("de-DE") : "—"}
                    </td>
                    <td style={{ padding: "8px 10px", whiteSpace: "nowrap" }}>
                      <button
                        type="button"
                        className="btn btn-secondary"
                        disabled={busyId === u.id}
                        onClick={() => void handleReset(u)}
                      >
                        Passwort zurücksetzen
                      </button>{" "}
                      <button
                        type="button"
                        className="btn btn-secondary"
                        disabled={busyId === u.id}
                        onClick={() => void handleGrantGold(u)}
                      >
                        Gold vergeben
                      </button>{" "}
                      <button
                        type="button"
                        className="btn btn-ghost"
                        disabled={busyId === u.id || self}
                        title={self ? "Das eigene Konto lässt sich hier nicht löschen." : undefined}
                        onClick={() => void handleDelete(u)}
                      >
                        Löschen
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
