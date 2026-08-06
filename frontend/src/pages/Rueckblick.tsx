// Monats-Rückblick (/rueckblick) — der Monat als „Wrapped"-Story (§11).
//
// Vollbild-Karten, wie Instagram-Storys: oben Fortschrittsbalken, links/rechts
// tippen blättert. Jede Zahl kommt aus /api/me/recap, also aus echten Fahrten —
// ein leerer oder schwacher Monat wird ehrlich gezeigt (§3.2), nie geschönt.
// Der Bild-Export (Insta-Story) kommt in Etappe 3.

import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import * as api from "../api";
import { localeTag, useI18n, useT } from "../i18n";
import { useUnits } from "../units";
import type { Recap } from "../types";

// Dezimalstunden → „h:mm" (12,5 → „12:30"). Für die Monats-Bewegungszeit.
function hm(hours: number): string {
  const total = Math.max(0, Math.round(hours * 60));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

export default function Rueckblick() {
  const t = useT();
  const { lang } = useI18n();
  const u = useUnits();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const [recap, setRecap] = useState<Recap | null>(null);
  const [fehler, setFehler] = useState(false);
  const [i, setI] = useState(0);

  const year = params.get("year");
  const month = params.get("month");

  useEffect(() => {
    setRecap(null);
    setFehler(false);
    setI(0);
    const ref = year && month ? { year: Number(year), month: Number(month) } : undefined;
    api.getRecap(ref).then(setRecap).catch(() => setFehler(true));
  }, [year, month]);

  const monthName = useMemo(() => {
    if (!recap) return "";
    return new Date(recap.year, recap.month - 1, 1).toLocaleDateString(localeTag(lang), {
      month: "long",
      year: "numeric",
    });
  }, [recap, lang]);

  const slides = useMemo(() => (recap ? buildSlides(recap, t, u, monthName) : []), [recap, t, u, monthName]);

  if (fehler) {
    return (
      <div className="sq-story-shell">
        <div className="sq-story-card">
          <p>{t("recap.error")}</p>
          <button className="btn btn-primary" onClick={() => nav("/dashboard")}>
            {t("recap.close")}
          </button>
        </div>
      </div>
    );
  }
  if (!recap) return <div className="sq-story-shell"><p style={{ color: "#fff" }}>{t("recap.loading")}</p></div>;

  // Leerer Monat: keine Story, ein ehrlicher Hinweis (§3.2).
  if (!recap.has_rides) {
    return (
      <div className="sq-story-shell">
        <div className="sq-story-card">
          <div className="sq-story-kicker">{monthName}</div>
          <div className="sq-story-big">🚲</div>
          <p className="sq-story-lead">{t("recap.empty")}</p>
          <button className="btn btn-primary" onClick={() => nav("/dashboard")}>
            {t("recap.close")}
          </button>
        </div>
      </div>
    );
  }

  const last = i >= slides.length - 1;
  const next = () => setI((n) => Math.min(n + 1, slides.length - 1));
  const prev = () => setI((n) => Math.max(n - 1, 0));

  return (
    <div className="sq-story-shell">
      <div className={`sq-story-card grad-${i % 4}`}>
        {/* Fortschrittsbalken oben */}
        <div className="sq-story-bars">
          {slides.map((_, k) => (
            <span key={k} className={`sq-story-bar${k <= i ? " on" : ""}`} />
          ))}
        </div>

        {/* Tipp-Zonen: links zurück, rechts weiter */}
        <button className="sq-story-tap left" aria-label={t("recap.prev")} onClick={prev} />
        <button className="sq-story-tap right" aria-label={t("recap.next")} onClick={next} />

        <button className="sq-story-close" aria-label={t("recap.close")} onClick={() => nav("/dashboard")}>
          ✕
        </button>

        <div className="sq-story-body">{slides[i]}</div>

        {last && (
          <button className="btn btn-primary sq-story-done" onClick={() => nav("/dashboard")}>
            {t("recap.done")}
          </button>
        )}
      </div>
    </div>
  );
}

type Slide = React.ReactNode;
type TFunc = ReturnType<typeof useT>;
type Units = ReturnType<typeof useUnits>;

function buildSlides(recap: Recap, t: TFunc, u: Units, monthName: string): Slide[] {
  const m = recap.metrics;
  const prev = recap.previous;
  const best = recap.best;
  const ms = recap.milestones;
  const slides: Slide[] = [];

  // 1 — Cover
  slides.push(
    <>
      <div className="sq-story-kicker">{t("recap.coverKicker")}</div>
      <div className="sq-story-title">{monthName}</div>
      <p className="sq-story-lead">{t("recap.coverLead", { rides: m.ride_count })}</p>
    </>,
  );

  // 2 — Distanz
  slides.push(
    <>
      <div className="sq-story-kicker">{t("recap.distanceKicker")}</div>
      <div className="sq-story-big">{u.distance(m.distance_km * 1000)}</div>
      <p className="sq-story-lead">{t("recap.distanceLead", { rides: m.ride_count })}</p>
    </>,
  );

  // 3 — Höhenmeter + Bewegungszeit
  slides.push(
    <>
      <div className="sq-story-kicker">{t("recap.climbTimeKicker")}</div>
      <div className="sq-story-big">{u.elevation(m.ascent_m)}</div>
      <p className="sq-story-lead">{t("recap.timeLead", { time: hm(m.moving_hours) })}</p>
    </>,
  );

  // 4 — XP (+ Stufen-Aufstieg, wenn es einen gab)
  const stufeUp = ms.stufe_end && ms.stufe_end !== ms.stufe_start;
  slides.push(
    <>
      <div className="sq-story-kicker">{t("recap.xpKicker")}</div>
      <div className="sq-story-big">{u.num(Math.round(m.xp))} XP</div>
      {stufeUp ? (
        <p className="sq-story-lead">
          {ms.stufe_start
            ? t("recap.stufeUp", {
                from: t(`terms.stufe.${ms.stufe_start}`),
                to: t(`terms.stufe.${ms.stufe_end}`),
              })
            : t("recap.stufeFirst", { to: t(`terms.stufe.${ms.stufe_end}`) })}
        </p>
      ) : (
        <p className="sq-story-lead">{t("recap.xpLead")}</p>
      )}
    </>,
  );

  // 5 — Bester Moment (nur wenn es überhaupt einen Wert gibt)
  const hasBest =
    best.longest_ride_km != null ||
    best.most_ascent_m != null ||
    best.best_20min_w != null ||
    best.top_speed_kmh != null;
  if (hasBest) {
    slides.push(
      <>
        <div className="sq-story-kicker">{t("recap.bestKicker")}</div>
        <ul className="sq-story-list">
          {best.longest_ride_km != null && (
            <li>🏁 {t("recap.bestLongest", { v: u.distance(best.longest_ride_km * 1000) })}</li>
          )}
          {best.most_ascent_m != null && (
            <li>⛰️ {t("recap.bestClimb", { v: u.elevation(best.most_ascent_m) })}</li>
          )}
          {best.best_20min_w != null && (
            <li>⚡ {t("recap.bestPower", { v: u.num(Math.round(best.best_20min_w)) })}</li>
          )}
          {best.top_speed_kmh != null && (
            <li>💨 {t("recap.bestSpeed", { v: u.speed(best.top_speed_kmh / 3.6) })}</li>
          )}
        </ul>
      </>,
    );
  }

  // 6 — Vergleich zum Vormonat (nur wenn der Vormonat Fahrten hatte)
  if (prev.ride_count > 0) {
    slides.push(
      <>
        <div className="sq-story-kicker">{t("recap.vsKicker")}</div>
        <ul className="sq-story-list">
          <li>{deltaLine(t("recap.vsDistance"), m.distance_km, prev.distance_km, (v) => u.distance(v * 1000))}</li>
          <li>{deltaLine(t("recap.vsTime"), m.moving_hours, prev.moving_hours, (v) => `${hm(v)} h`)}</li>
          <li>{deltaLine(t("recap.vsClimb"), m.ascent_m, prev.ascent_m, (v) => u.elevation(v))}</li>
          <li>{deltaLine(t("recap.vsXp"), m.xp, prev.xp, (v) => `${u.num(Math.round(v))} XP`)}</li>
        </ul>
      </>,
    );
  }

  // 7 — Meilensteine (nur wenn es welche gibt)
  const hasMilestones = ms.new_pois > 0 || ms.completed_campaigns.length > 0;
  if (hasMilestones) {
    slides.push(
      <>
        <div className="sq-story-kicker">{t("recap.milestonesKicker")}</div>
        <ul className="sq-story-list">
          {ms.new_pois > 0 && <li>📍 {t("recap.msPois", { count: ms.new_pois })}</li>}
          {ms.completed_campaigns.map((title) => (
            <li key={title}>👑 {t("recap.msCampaign", { title })}</li>
          ))}
        </ul>
      </>,
    );
  }

  // Abschluss
  slides.push(
    <>
      <div className="sq-story-kicker">{monthName}</div>
      <div className="sq-story-big">💪</div>
      <p className="sq-story-lead">{t("recap.outro")}</p>
    </>,
  );

  return slides;
}

// Eine Vergleichszeile mit Pfeil. Ehrlich auch nach unten (§3.2): weniger
// gefahren ist kein Versagen, nur ein anderes Kapitel — darum kein „schlecht".
function deltaLine(
  label: string,
  now: number,
  before: number,
  fmt: (v: number) => string,
): string {
  const diff = now - before;
  const arrow = diff > 0 ? "▲" : diff < 0 ? "▼" : "▬";
  const pct = before > 0 ? Math.round((Math.abs(diff) / before) * 100) : 0;
  const change = before > 0 ? ` (${arrow} ${pct} %)` : ` ${arrow}`;
  return `${label}: ${fmt(now)}${change}`;
}
