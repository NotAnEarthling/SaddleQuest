// Werkstatt (Konzept 06.12.2026): gemeinsame Text-Helfer für Werkstatt-Seite,
// Stall-Ampel, Quest-Karte und Fahrt-Auswertung. Die Zahlen kommen fertig vom
// Server (core/maintenance.py); hier wird nur daraus Text.

import type { TFunc } from "../i18n";
import type { ChainLube, WearState, WorkshopTask } from "../types";

/** Reifen und Beläge gibt es vorn und hinten (Werkstatt-Ausbau 27.12.2026). */
export type PartPosition = "front" | "rear";

function lookup(t: TFunc, key: string): string | null {
  const text = t(key);
  return text === key ? null : text;
}

export function partName(t: TFunc, kind: string, label?: string | null, position?: PartPosition | null): string {
  if (label) return position ? `${label} (${t(`workshop.positions.${position}`)})` : label;
  if (position) {
    const own = lookup(t, `workshop.partsByPosition.${kind}_${position}`);
    if (own) return own;
  }
  return lookup(t, `workshop.parts.${kind}`) ?? kind;
}

/** Gewachste Kette (Tropf- oder Heißwachs)? */
export function isWax(lube?: ChainLube | null): boolean {
  return lube === "drip_wax" || lube === "hot_wax";
}

export function taskTitle(
  t: TFunc,
  kind: string,
  task: string,
  position?: PartPosition | null,
  chainLube?: ChainLube | null,
): string {
  // Eine gewachste Kette wird nachgewachst, nicht geölt.
  if (kind === "chain" && task === "lube" && isWax(chainLube)) {
    const own = lookup(t, "workshop.taskTitles.chain_lube_wax");
    if (own) return own;
  }
  if (position) {
    const own = lookup(t, `workshop.taskTitlesByPosition.${kind}_${task}_${position}`);
    if (own) return own;
  }
  return lookup(t, `workshop.taskTitles.${kind}_${task}`) ?? t(`workshop.taskTitles.custom_check`);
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

/**
 * Große Zahlen für Liste und Teil-Seite: genutzt (in der Metrik, die am
 * nächsten am Intervall ist) und wie viel Prozent noch übrig sind.
 */
export function usedRemaining(task: WorkshopTask): { value: number; unit: "km" | "h" | "months"; remaining: number } {
  const iv = task.interval;
  const options: { share: number; value: number; unit: "km" | "h" | "months" }[] = [];
  if (iv.km) {
    const v = task.effective ? task.km_effective : task.km_driven;
    options.push({ share: v / iv.km, value: Math.round(task.km_driven), unit: "km" });
  }
  if (iv.hours) options.push({ share: task.hours / iv.hours, value: Math.round(task.hours), unit: "h" });
  if (iv.months) {
    const m = task.days / 30.4375;
    options.push({ share: m / iv.months, value: Math.round(m * 10) / 10, unit: "months" });
  }
  options.sort((a, b) => b.share - a.share);
  const best = options[0] ?? { share: task.share, value: Math.round(task.km_driven), unit: "km" as const };
  const share = Math.max(best.share, task.share);
  return { value: best.value, unit: best.unit, remaining: Math.max(0, Math.min(100, Math.round((1 - share) * 100))) };
}
