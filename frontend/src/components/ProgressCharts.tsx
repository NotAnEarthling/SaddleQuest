// Verlaufsgraphen (PROJECT.md §3/§5): „Wie habe ich mich entwickelt?"
//
// Handgezeichnetes SVG statt Chart-Bibliothek. Zwei Gruende: Das Frontend wird
// auf dem Pi gebaut (1 GB RAM, braucht dafuer schon echten Disk-Swap) — recharts
// & Co. wuerden Bundle und Build-Speicher aufblaehen. Und MirrorFigure.tsx macht
// es genauso; eine Abhaengigkeit fuer vier Kurven waere hier der Fremdkoerper.
//
// EHRLICHKEIT DER ACHSEN (§3): Die y-Achse startet IMMER bei 0. Ein
// abgeschnittener Nullpunkt laesst jede Delle wie einen Absturz und jeden
// Huegel wie einen Durchbruch aussehen — je nach Laune der Daten ein
// schmeichelnder oder ein dramatisierender Spiegel. Und Luecken unterbrechen
// die Linie, statt ueberbrueckt zu werden: Eine durchgezogene Linie ueber einen
// Zeitraum ohne Messung hinweg wuerde Daten behaupten, die es nicht gibt.

import { useCallback, useEffect, useState } from "react";
import * as api from "../api";
import { localeTag, useI18n, useT, type TFunc } from "../i18n";
import { useUnits } from "../units";
import { skillColor } from "../theme";
import type { History, HistoryPoint, HistorySpan } from "../types";

const SPANS: { key: HistorySpan; labelKey: string }[] = [
  { key: "weeks", labelKey: "progressCharts.spanWeeks" },
  { key: "months", labelKey: "progressCharts.spanMonths" },
  { key: "years", labelKey: "progressCharts.spanYears" },
];

// Skill-Farben aus den zentralen Design-Tokens (theme.ts).
const SKILL_FARBEN = skillColor;

const W = 320;
const H = 90;
const PAD_L = 4;
const PAD_B = 12;

function formatTag(iso: string, bucket: string, lang: string): string {
  const d = new Date(iso);
  const tag = localeTag(lang);
  if (bucket === "month") {
    return d.toLocaleDateString(tag, { month: "short", year: "2-digit" });
  }
  return d.toLocaleDateString(tag, { day: "2-digit", month: "2-digit" });
}

/** x-Position eines Punktes; bei nur einem Punkt mittig statt am Rand. */
function xAt(i: number, n: number): number {
  if (n <= 1) return W / 2;
  return PAD_L + (i * (W - 2 * PAD_L)) / (n - 1);
}

function yAt(value: number, max: number): number {
  const usable = H - PAD_B;
  if (max <= 0) return usable;
  return usable - (value / max) * (usable - 2);
}

type Serie = { key: string; label: string; color: string; values: (number | null)[] };

/** Linien-Diagramm mit Nullpunkt-Achse; null unterbricht die Linie. */
function LineChart({
  serien,
  labels,
  einheit,
  max,
  leerHinweis,
}: {
  serien: Serie[];
  labels: string[];
  einheit: string;
  max: number;
  leerHinweis?: string;
}) {
  const t = useT();
  const n = labels.length;
  // Hat ueberhaupt eine Serie einen echten Wert? Sonst waere der Graph eine
  // leere Flaeche mit "max 1" — das sieht nach einem Fehler aus, ist aber nur
  // "noch keine Daten". Ein klarer Satz ist ehrlicher als ein Geister-Chart.
  const hatDaten = serien.some((s) => s.values.some((v) => v !== null));
  if (!hatDaten) {
    return <p className="chart-leer">{leerHinweis ?? t("progressCharts.noData")}</p>;
  }
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img">
        <line x1={0} y1={H - PAD_B} x2={W} y2={H - PAD_B} className="chart-axis" />
        {serien.map((s) => {
          const stuecke: string[] = [];
          let d = "";
          s.values.forEach((v, i) => {
            if (v === null) {
              if (d) stuecke.push(d);
              d = "";
              return;
            }
            d += `${d ? "L" : "M"}${xAt(i, n).toFixed(1)},${yAt(v, max).toFixed(1)}`;
          });
          if (d) stuecke.push(d);
          return stuecke.map((pfad, k) => (
            <path
              key={`${s.key}-${k}`}
              d={pfad}
              fill="none"
              stroke={s.color}
              strokeWidth={1.6}
            />
          ));
        })}
      </svg>
      <div className="chart-legend">
        {serien.map((s) => (
          <span key={s.key}>
            <i style={{ background: s.color }} /> {s.label}
          </span>
        ))}
        <span className="chart-max">
          max {max.toFixed(max < 10 ? 1 : 0)} {einheit}
        </span>
      </div>
      <div className="chart-x">
        <span>{labels[0]}</span>
        {n > 2 && <span>{labels[Math.floor(n / 2)]}</span>}
        <span>{labels[n - 1]}</span>
      </div>
    </>
  );
}

/** Balken-Diagramm fuer Flussgroessen (Summe je Zeitraum). */
function BarChart({
  values,
  labels,
  einheit,
  color,
}: {
  values: number[];
  labels: string[];
  einheit: string;
  color: string;
}) {
  const n = values.length;
  const max = Math.max(...values, 1);
  const breite = Math.max(1, (W - 2 * PAD_L) / Math.max(n, 1) - 1);
  return (
    <>
      <svg viewBox={`0 0 ${W} ${H}`} className="chart" role="img">
        <line x1={0} y1={H - PAD_B} x2={W} y2={H - PAD_B} className="chart-axis" />
        {values.map((v, i) => {
          const y = yAt(v, max);
          return (
            <rect
              key={i}
              x={xAt(i, n) - breite / 2}
              y={y}
              width={breite}
              height={Math.max(0, H - PAD_B - y)}
              fill={color}
            />
          );
        })}
      </svg>
      <div className="chart-legend">
        <span className="chart-max">
          max {max.toFixed(max < 10 ? 1 : 0)} {einheit}
        </span>
      </div>
      <div className="chart-x">
        <span>{labels[0]}</span>
        {n > 2 && <span>{labels[Math.floor(n / 2)]}</span>}
        <span>{labels[n - 1]}</span>
      </div>
    </>
  );
}

function Karte({
  titel,
  erklaerung,
  children,
}: {
  titel: string;
  erklaerung: string;
  children: React.ReactNode;
}) {
  return (
    <section className="chart-card">
      <h3>{titel}</h3>
      {children}
      <p className="reason">{erklaerung}</p>
    </section>
  );
}

export default function ProgressCharts() {
  const { t, lang } = useI18n();
  const u = useUnits();
  const [span, setSpan] = useState<HistorySpan>("months");
  const [history, setHistory] = useState<History | null>(null);
  const [error, setError] = useState<string | null>(null);

  const laden = useCallback(async () => {
    try {
      setHistory(await api.getHistory(span));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }, [span]);

  useEffect(() => {
    void laden();
  }, [laden]);

  const punkte: HistoryPoint[] = history?.points ?? [];
  const bucket = history?.bucket ?? "week";
  const labels = punkte.map((p) => formatTag(p.day, bucket, lang));
  const skillLabel = (key: string): string => skillLabelFor(t, key);

  return (
    <section className="card">
      <h2>{t("progressCharts.title")}</h2>
      <div className="focus-row">
        <span className="bar-label">{t("progressCharts.period")}</span>
        {SPANS.map((s) => (
          <button
            key={s.key}
            className={`focus-btn ${span === s.key ? "focus-active" : ""}`}
            onClick={() => setSpan(s.key)}
          >
            {t(s.labelKey)}
          </button>
        ))}
      </div>

      {error && <p className="error">{error}</p>}

      {punkte.length === 0 ? (
        <p className="reason">{t("progressCharts.empty")}</p>
      ) : (
        <div className="charts">
          <Karte
            titel={t("progressCharts.formTitle")}
            erklaerung={t("progressCharts.formExpl")}
          >
            <LineChart
              labels={labels}
              einheit=""
              max={Math.max(...punkte.flatMap((p) => [p.fitness, p.fatigue]), 1)}
              serien={[
                {
                  key: "fitness",
                  label: t("progressCharts.form"),
                  color: "#8ce99a",
                  values: punkte.map((p) => p.fitness),
                },
                {
                  key: "fatigue",
                  label: t("progressCharts.fatigue"),
                  color: "#ff8787",
                  values: punkte.map((p) => p.fatigue),
                },
              ]}
            />
          </Karte>

          <Karte
            titel={t("progressCharts.distTitle")}
            erklaerung={t("progressCharts.distExpl")}
          >
            <BarChart
              labels={labels}
              einheit={u.distanceUnit}
              color="#7cc4ff"
              values={punkte.map((p) => u.distanceValue(p.distance_m))}
            />
          </Karte>

          <Karte
            titel={t("progressCharts.wattTitle")}
            erklaerung={t("progressCharts.wattExpl")}
          >
            <LineChart
              labels={labels}
              einheit="W"
              max={Math.max(
                ...punkte.map((p) => Math.max(p.best_20min_w ?? 0, p.normalized_power_w ?? 0)),
                1,
              )}
              serien={[
                {
                  key: "best20",
                  label: t("progressCharts.best20"),
                  color: "#ffd166",
                  values: punkte.map((p) => p.best_20min_w),
                },
                {
                  key: "np",
                  label: t("progressCharts.avg"),
                  color: "#b197fc",
                  values: punkte.map((p) => p.normalized_power_w),
                },
              ]}
            />
          </Karte>

          <Karte
            titel={t("progressCharts.speedTitle")}
            erklaerung={t("progressCharts.speedExpl")}
          >
            <LineChart
              labels={labels}
              einheit={u.speedUnit}
              leerHinweis={t("progressCharts.speedEmpty")}
              max={Math.max(...punkte.map((p) => u.speedValue(p.top_speed_mps ?? 0)), 1)}
              serien={[
                {
                  key: "top",
                  label: t("progressCharts.peak"),
                  color: "#ff8787",
                  values: punkte.map((p) =>
                    p.top_speed_mps === null ? null : u.speedValue(p.top_speed_mps),
                  ),
                },
                {
                  key: "avg",
                  label: t("progressCharts.avg"),
                  color: "#7cc4ff",
                  values: punkte.map((p) =>
                    p.avg_speed_mps === null ? null : u.speedValue(p.avg_speed_mps),
                  ),
                },
              ]}
            />
          </Karte>

          <Karte
            titel={t("progressCharts.skillTitle")}
            erklaerung={t("progressCharts.skillExpl")}
          >
            <LineChart
              labels={labels}
              einheit={t("progressCharts.points")}
              max={Math.max(...punkte.flatMap((p) => Object.values(p.skills)), 1)}
              serien={Object.keys(SKILL_FARBEN).map((key) => ({
                key,
                label: skillLabel(key),
                color: SKILL_FARBEN[key],
                values: punkte.map((p) => p.skills[key] ?? 0),
              }))}
            />
          </Karte>
        </div>
      )}
    </section>
  );
}

// Skill-Namen aus dem zentralen Vokabular (terms.tree.*.label); unbekannte
// Schluessel fallen auf sich selbst zurueck.
function skillLabelFor(t: TFunc, key: string): string {
  const label = t(`terms.tree.${key}.label`);
  return label === `terms.tree.${key}.label` ? key : label;
}
