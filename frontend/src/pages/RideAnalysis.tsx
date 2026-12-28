// Fahrt-Analyse (/rides/:id) — uebernommen aus design/Ride-Analyse.dc.html.
//
// Abweichungen, alle aus fehlenden Daten heraus und nicht aus Geschmack:
//  · Der Entwurf zeigt „Streckenkarte (Platzhalter)" als SVG. Hier steht die
//    echte Leaflet-Karte samt Hoehen-, Watt- und Puls-Kurven aus RideTrackView.
//  · „Quest erfuellt: Huegel-Boss" faellt weg — eine Fahrt weiss nicht, welche
//    Quest sie erledigt hat, die Verknuepfung gibt es im Backend nicht.
//  · Kennzahlen: Ø Leistung, Ø Herzfrequenz, Kalorien und die erhaltenen XP
//    liefert die API nicht. Stattdessen stehen dort die Werte, die es gibt —
//    beste 20 Minuten, Normalized Power, beste 20-Minuten-HF, Hoehenmeter,
//    Netto-Schnitt, Spitze. Erfundene Kalorien waeren eine Zahl ohne Deckung.
//  · Der Knopf „Powermeter koppeln" fehlt: Saddlequest koppelt keine Sensoren,
//    es liest, was in der Datei steht (§15). Ein Knopf, der nichts koppeln
//    kann, waere ein Versprechen ohne Grundlage.

import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import * as api from "../api";
import RideTrackView from "../components/RideTrackView";
import SkillTree from "../components/SkillTree";
import { useDash } from "../hooks/useDash";
import { localeTag, useI18n, type TFunc } from "../i18n";
import { useUnits } from "../units";
import type { Ride, RideWear } from "../types";
import { taskTitle } from "../lib/workshop";

export default function RideAnalysis() {
  const { t, lang } = useI18n();
  const u = useUnits();
  const { rides, refresh } = useDash();
  const navigate = useNavigate();
  const { id } = useParams();
  const location = useLocation();
  const [error, setError] = useState<string | null>(null);
  const ride = rides.find((r) => String(r.id) === id);

  // Belohnungs-Karte (§8/§9) nur direkt NACH dem Aufzeichnen zeigen — der
  // Aufnahme-Abschluss navigiert hierher mit state.justRecorded. Beim späteren
  // Durchblättern alter Fahrten bleibt sie aus (dort wäre der Mana-Vergleich mit
  // dem heutigen Stand irreführend).
  const justRecorded = Boolean((location.state as { justRecorded?: boolean } | null)?.justRecorded);
  const [reward, setReward] = useState<api.RideReward | null>(null);
  useEffect(() => {
    if (!justRecorded || !id) return;
    let cancelled = false;
    api
      .getRideReward(Number(id))
      .then((r) => {
        if (!cancelled) setReward(r);
      })
      .catch(() => {
        /* Kür — bei Fehler bleibt die Karte aus */
      });
    return () => {
      cancelled = true;
    };
  }, [justRecorded, id]);

  // Werkstatt (Konzept 06.12.2026): eine Zeile „Verschleiß dieser Fahrt" und was
  // dadurch fällig wurde. null = Rad ohne Werkstatt → Zeile bleibt weg.
  const [wear, setWear] = useState<RideWear | null>(null);
  useEffect(() => {
    if (!id) return;
    let cancelled = false;
    api
      .getRideWear(Number(id))
      .then((w) => {
        if (!cancelled) setWear(w);
      })
      .catch(() => {
        /* Beiwerk */
      });
    return () => {
      cancelled = true;
    };
  }, [id]);

  async function setRpe(wert: number) {
    if (!ride) return;
    setError(null);
    try {
      await api.setRideRpe(ride.id, wert);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  if (!ride) {
    return (
      <div className="sq-panel">
        <p>{t("rideAnalysis.notFound")}</p>
        <Link className="btn btn-secondary" to="/rides" style={{ alignSelf: "flex-start" }}>
          {t("rideAnalysis.backToRides")}
        </Link>
      </div>
    );
  }

  // Netto-Schnitt als Rohwert in m/s — die Anzeige-Einheit macht u.speed().
  const nettoMps =
    ride.moving_time_s && ride.moving_time_s > 0
      ? ride.distance_m / ride.moving_time_s
      : null;
  const hmProKm =
    ride.ascent_m !== null && ride.distance_m > 1000
      ? ride.ascent_m / (ride.distance_m / 1000)
      : null;

  return (
    <>
      {error && <p className="error">{error}</p>}

      <Link className="btn btn-ghost" to="/rides" style={{ alignSelf: "flex-start" }}>
        {t("rideAnalysis.backShort")}
      </Link>

      {reward && (
        <div className="sq-reward-card">
          {reward.leveled_up && (
            <div className="sq-reward-levelup">🎉 {t("reward.levelUp", { level: reward.level })}</div>
          )}
          <div className="sq-reward-title">{t("reward.title")}</div>
          <div className="sq-reward-stats">
            <span className="sq-reward-xp">
              +{Math.round(reward.xp_earned)} XP
              {reward.xp_capped ? ` · ${t("reward.capped")}` : ""}
            </span>
            <span className="sq-reward-mana">
              ✦ Mana {Math.round(reward.mana_before * 100)}% → {Math.round(reward.mana_after * 100)}%
              {reward.mana_after < reward.mana_before - 0.001 ? " ▾" : ""}
            </span>
            {reward.effort_score != null && (
              <span className="sq-reward-effort">
                ⚡ {t("reward.effort")}: {Math.round(reward.effort_score)}
              </span>
            )}
          </div>
        </div>
      )}

      {wear && wear.km > 0 && (
        <Link to={`/werkstatt/${wear.bike_id}`} className="sq-ws-ridewear">
          🔧 {t("workshop.rideWear", { km: Math.round(wear.chain_km_effective) })}
          {wear.rain_share > 0.05 ? ` (${t("workshop.rideWearRain", { pct: Math.round(wear.rain_share * 100) })})` : ""}
          {wear.newly_due.length > 0 && (
            <strong>
              {" · "}
              {t("workshop.nowDue", {
                list: wear.newly_due.map((d) => taskTitle(t, d.kind, d.task, d.position, d.chain_lube)).join(", "),
              })}
            </strong>
          )}
        </Link>
      )}

      <div
        style={{
          display: "flex",
          alignItems: "baseline",
          justifyContent: "space-between",
          gap: 16,
          flexWrap: "wrap",
        }}
      >
        <div>
          <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>
            {ride.is_ebike ? "🔋 " : ""}
            {ride.name ?? t("rideAnalysis.defaultName")}
          </div>
          <div style={{ color: "var(--color-neutral-700)", marginTop: 4 }}>
            {new Date(ride.start_time).toLocaleString(localeTag(lang), {
              dateStyle: "medium",
              timeStyle: "short",
            })}{" "}
            · {u.distance(ride.distance_m)} · {dauer(ride.duration_s, t)}
          </div>
        </div>
        {hmProKm !== null && (
          <span className="sq-terrain">
            {t("rideAnalysis.terrain", {
              terrain: hmProKm >= 10 ? t("rideAnalysis.terrainHilly") : t("rideAnalysis.terrainFlat"),
              mpk: u.climbPerDistance(hmProKm),
            })}
          </span>
        )}
      </div>

      <div className="sq-analyse-grid">
        <div className="sq-effort">
          <div className="sq-effort-ring">
            <div
              className="track"
              style={{
                background: `conic-gradient(var(--color-accent) 0% ${effortAnteil(
                  ride,
                )}%, var(--color-accent-2-300) ${effortAnteil(ride)}% 100%)`,
              }}
            />
            <div className="mitte">
              <div style={{ fontFamily: "var(--font-heading)", fontSize: 40, lineHeight: 1 }}>
                {ride.effort_score !== null ? Math.round(ride.effort_score) : "—"}
              </div>
              <div style={{ fontSize: 12, color: "var(--color-neutral-600)" }}>
                {t("rideAnalysis.effortScore")}
              </div>
            </div>
          </div>
          <div
            style={{ fontSize: 13, color: "var(--color-accent-2-800)", textAlign: "center" }}
          >
            {effortWort(ride.effort_score, t)}
          </div>
        </div>

        <div className="sq-metrics">
          <Kennzahl label={t("rideAnalysis.distance")} wert={u.distance(ride.distance_m)} />
          <Kennzahl label={t("rideAnalysis.ascent")} wert={ride.ascent_m !== null ? u.elevation(ride.ascent_m) : "—"} />
          <Kennzahl label={t("rideAnalysis.durationGross")} wert={dauer(ride.duration_s, t)} />
          <Kennzahl
            label={t("rideAnalysis.netAvg")}
            wert={nettoMps !== null ? u.speed(nettoMps) : "—"}
          />
          <Kennzahl
            label={t("rideAnalysis.best20")}
            wert={ride.best_20min_w !== null ? `${Math.round(ride.best_20min_w)} W` : "—"}
          />
          <Kennzahl
            label={t("rideAnalysis.normalized")}
            wert={
              ride.normalized_power_w !== null ? `${Math.round(ride.normalized_power_w)} W` : "—"
            }
          />
          <Kennzahl
            label={t("rideAnalysis.best20hr")}
            wert={ride.best_20min_hr != null ? `${Math.round(ride.best_20min_hr)} bpm` : "—"}
          />
          <Kennzahl
            label={t("rideAnalysis.topSpeed")}
            wert={ride.top_speed_mps !== null ? u.speed(ride.top_speed_mps) : "—"}
          />
          <Kennzahl
            label={t("rideAnalysis.newland")}
            wert={ride.new_gravel_m ? `🧭 ${u.elevation(ride.new_gravel_m)}` : "—"}
            akzent={Boolean(ride.new_gravel_m)}
          />
        </div>
      </div>

      <Kalibrierung ride={ride} t={t} />

      {/* Karte, Höhenprofil und Kurven aus der gespeicherten Zeitreihe. */}
      {/* key: nach „Höhe neu berechnen" das geglättete Profil neu laden. */}
      <RideTrackView key={`${ride.id}-${ride.ascent_m ?? "x"}`} ride={ride} />

      {Object.keys(ride.skill_points).length > 0 && (
        <div className="sq-panel">
          <div className="sq-panel-title">{t("rideAnalysis.skillPoints")}</div>
          <SkillTree skills={ride.skill_points} title={false} />
        </div>
      )}

      <div
        style={{
          background: "var(--color-accent-100)",
          border: "1.5px solid var(--color-accent-200)",
          borderRadius: 18,
          padding: 22,
          boxShadow: "0 6px 14px rgba(0,0,0,.16)",
        }}
      >
        <div
          style={{ fontFamily: "var(--font-heading)", fontSize: 18, color: "var(--color-accent-800)" }}
        >
          {t("rideAnalysis.rpeTitle")}
        </div>
        <div style={{ fontSize: 14, color: "var(--color-neutral-800)", marginTop: 4 }}>
          {t("rideAnalysis.rpeSub")}
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 14 }}>
          {Array.from({ length: 10 }, (_, i) => i + 1).map((n) => (
            <button
              key={n}
              type="button"
              className={`sq-rpe${ride.rpe === n ? " active" : ""}`}
              aria-pressed={ride.rpe === n}
              onClick={() => void setRpe(n)}
            >
              {n}
            </button>
          ))}
        </div>
        {ride.rpe !== null && (
          <div style={{ marginTop: 10, fontSize: 14, color: "var(--color-accent-700)" }}>
            {t("rideAnalysis.rpeSaved", { rpe: ride.rpe })}
          </div>
        )}
      </div>

      <Korrektur
        ride={ride}
        t={t}
        onChanged={refresh}
        onDeleted={async () => {
          navigate("/rides");
          await refresh();
        }}
      />

      <button className="btn btn-ghost" onClick={() => navigate("/rides")}>
        {t("rideAnalysis.backToRides")}
      </button>
    </>
  );
}

// Fahrt nachträglich korrigieren (Anlass: GPS-Höhensprünge, 19.12.2026 — 318 Hm
// auf 5,3 km flacher Runde). Löschen mit Rückfrage IN der Seite statt
// window.confirm: Dialoge des WebViews (iOS/Android-App) sind nicht überall
// gleich verlässlich.
function Korrektur({
  ride,
  t,
  onChanged,
  onDeleted,
}: {
  ride: Ride;
  t: TFunc;
  onChanged: () => Promise<void>;
  onDeleted: () => Promise<void>;
}) {
  const u = useUnits();
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function recompute() {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      const neu = await api.recomputeRideElevation(ride.id);
      const hm = (v: number | null) => (v !== null ? u.elevation(v) : "—");
      const eff = (v: number | null) => (v !== null ? String(Math.round(v)) : "—");
      setDone(
        t("rideAnalysis.correct.recomputeDone", {
          ascentBefore: hm(ride.ascent_m),
          ascentAfter: hm(neu.ascent_m),
          effortBefore: eff(ride.effort_score),
          effortAfter: eff(neu.effort_score),
        }),
      );
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await api.deleteRide(ride.id);
      await onDeleted();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  return (
    <div className="sq-panel">
      <div className="sq-panel-title">{t("rideAnalysis.correct.title")}</div>
      <div style={{ fontSize: 14, color: "var(--color-neutral-700)" }}>
        {t("rideAnalysis.correct.sub")}
      </div>
      {error && <p className="error">{error}</p>}
      {done && <div style={{ fontSize: 14, color: "var(--color-accent-700)" }}>{done}</div>}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 8 }}>
        {ride.ascent_m !== null && (
          <button
            type="button"
            className="btn btn-secondary"
            disabled={busy}
            onClick={() => void recompute()}
          >
            {busy && !confirmDelete ? t("rideAnalysis.correct.recomputing") : t("rideAnalysis.correct.recompute")}
          </button>
        )}
        {!confirmDelete && (
          <button
            type="button"
            className="btn btn-ghost"
            disabled={busy}
            onClick={() => setConfirmDelete(true)}
          >
            🗑 {t("rideAnalysis.correct.delete")}
          </button>
        )}
      </div>
      {ride.ascent_m !== null && (
        <div style={{ fontSize: 13, color: "var(--color-neutral-600)" }}>
          {t("rideAnalysis.correct.recomputeHint")}
        </div>
      )}
      {confirmDelete && (
        <div
          role="alert"
          style={{
            marginTop: 8,
            padding: 12,
            borderRadius: 12,
            border: "1.5px solid var(--color-accent-200)",
            background: "var(--color-accent-100)",
          }}
        >
          <div style={{ fontSize: 14 }}>{t("rideAnalysis.correct.deleteConfirm")}</div>
          <div style={{ display: "flex", gap: 8, marginTop: 10, flexWrap: "wrap" }}>
            <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void remove()}>
              {t("rideAnalysis.correct.deleteYes")}
            </button>
            <button
              type="button"
              className="btn btn-ghost"
              disabled={busy}
              onClick={() => setConfirmDelete(false)}
            >
              {t("rideAnalysis.correct.deleteNo")}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function Kennzahl({ label, wert, akzent }: { label: string; wert: string; akzent?: boolean }) {
  return (
    <div
      className="sq-metric"
      style={akzent ? { background: "var(--color-accent-100)" } : undefined}
    >
      <div className="sq-metric-label">{label}</div>
      <div className="sq-metric-wert">{wert}</div>
    </div>
  );
}

// Der Kalibrierungs-Hinweis (§16): sagt, WIE sicher die Zahlen sind. Die
// Spannen stehen so in PROJECT.md §8/§16 — Powermeter ~±2 %, GPS-only ±15–20 %;
// mit Herzfrequenz dazwischen.
function Kalibrierung({ ride, t }: { ride: Ride; t: TFunc }) {
  const gemessen = ride.score_source === "power";
  const hf = ride.score_source === "hr";

  const titel = gemessen
    ? t("rideAnalysis.kalib.titleMeasured")
    : hf
      ? t("rideAnalysis.kalib.titleHr")
      : t("rideAnalysis.kalib.titlePhysics");
  const text = gemessen
    ? t("rideAnalysis.kalib.textMeasured")
    : hf
      ? t("rideAnalysis.kalib.textHr")
      : t("rideAnalysis.kalib.textPhysics");
  const guete = gemessen ? 100 : hf ? 62 : 30;
  const marke = gemessen
    ? t("rideAnalysis.kalib.markMeasured")
    : hf
      ? t("rideAnalysis.kalib.markHr")
      : t("rideAnalysis.kalib.markGps");

  return (
    <div className="sq-kalib">
      <div style={{ display: "flex", gap: 14, alignItems: "flex-start", maxWidth: 620 }}>
        <span className="sq-kalib-ic" aria-hidden>
          {gemessen ? "⚡" : hf ? "❤️" : "🛰"}
        </span>
        <div>
          <div style={{ fontWeight: 700, fontSize: 15 }}>{titel}</div>
          <div style={{ color: "var(--color-neutral-700)", fontSize: 14, marginTop: 4 }}>
            {text}
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginTop: 12 }}>
            <span style={{ fontSize: 13, color: "var(--color-neutral-600)" }}>
              {t("rideAnalysis.kalib.quality")}
            </span>
            <div className="sq-bar-track" style={{ width: 180, height: 10 }}>
              <div
                className="sq-bar-fill"
                style={{ width: `${guete}%`, background: "var(--color-accent-2-500)" }}
              />
            </div>
            <span style={{ fontSize: 13, fontWeight: 700, color: "var(--color-accent-2-700)" }}>
              {marke}
            </span>
          </div>
        </div>
      </div>
      {!gemessen && (
        <div style={{ fontSize: 13, color: "var(--color-neutral-600)", maxWidth: 260 }}>
          {t("rideAnalysis.kalib.footNote")}
        </div>
      )}
    </div>
  );
}

// Der Effort-Score ist TSS-artig: 100 entspricht einer harten Stunde an der
// Schwelle. Der Ring deckelt bei 100, damit eine 6-Stunden-Tour ihn nicht sprengt.
function effortAnteil(ride: Ride): number {
  if (ride.effort_score === null) return 0;
  return Math.max(0, Math.min(100, ride.effort_score));
}

function effortWort(score: number | null, t: TFunc): string {
  if (score === null) return t("rideAnalysis.effort.noScore");
  if (score >= 120) return t("rideAnalysis.effort.veryHard");
  if (score >= 80) return t("rideAnalysis.effort.hard");
  if (score >= 40) return t("rideAnalysis.effort.solid");
  return t("rideAnalysis.effort.easy");
}

function dauer(sekunden: number, t: TFunc): string {
  const stunden = Math.floor(sekunden / 3600);
  const minuten = Math.round((sekunden % 3600) / 60);
  return stunden > 0
    ? t("rideAnalysis.durHours", { h: stunden, mm: String(minuten).padStart(2, "0") })
    : t("rideAnalysis.durMin", { min: minuten });
}
