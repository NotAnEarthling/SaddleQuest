// Werkstatt (Konzept 06.12.2026): gemeinsame Text-Helfer für Werkstatt-Seite,
// Stall-Ampel, Quest-Karte und Fahrt-Auswertung. Die Zahlen kommen fertig vom
// Server (core/maintenance.py); hier wird nur daraus Text.

import type { TFunc } from "../i18n";
import type { WearState, WorkshopTask } from "../types";

export function partName(t: TFunc, kind: string, label?: string | null): string {
  if (label) return label;
  const key = `workshop.parts.${kind}`;
  const text = t(key);
  return text === key ? kind : text;
}

export function taskTitle(t: TFunc, kind: string, task: string): string {
  const key = `workshop.taskTitles.${kind}_${task}`;
  const text = t(key);
  return text === key ? t(`workshop.taskTitles.custom_check`) : text;
}

/** Fortschritt in der Metrik, die gerade am nächsten am Intervall ist. */
export function progressText(t: TFunc, task: WorkshopTask): string {
  const iv = task.interval;
  const candidates: { share: number; text: string }[] = [];
  if (iv.km) {
    const value = task.effective ? task.km_effective : task.km_driven;
    candidates.push({
      share: value / iv.km,
      text: t(task.effective ? "workshop.progressKmEff" : "workshop.progressKm", {
        value: Math.round(value),
        interval: Math.round(iv.km),
      }),
    });
  }
  if (iv.hours) {
    candidates.push({
      share: task.hours / iv.hours,
      text: t("workshop.progressHours", { value: Math.round(task.hours), interval: Math.round(iv.hours) }),
    });
  }
  if (iv.months) {
    const months = task.days / 30.4375;
    candidates.push({
      share: months / iv.months,
      text: t("workshop.progressMonths", {
        value: Math.round(months * 10) / 10,
        interval: Math.round(iv.months * 10) / 10,
      }),
    });
  }
  candidates.sort((a, b) => b.share - a.share);
  return candidates[0]?.text ?? "";
}

export const STATE_COLORS: Record<WearState, string> = {
  ok: "var(--color-accent-2-700, #2f9e44)",
  soon: "#d9a800",
  due: "#e03131",
  overdue: "#c92a2a",
};

export function barColor(state: WearState): string {
  return STATE_COLORS[state];
}
