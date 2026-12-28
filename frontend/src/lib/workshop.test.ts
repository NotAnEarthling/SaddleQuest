import { describe, expect, it } from "vitest";

import { de } from "../i18n/locales/de";
import type { TFunc } from "../i18n";
import { partName, taskTitle } from "./workshop";

// Nachschlag nur im deutschen Wörterbuch, ohne React (wie `t`, unbekannt = Schlüssel).
const t: TFunc = (key) => {
  let node: unknown = de;
  for (const part of key.split(".")) {
    node = (node as Record<string, unknown> | undefined)?.[part];
  }
  return typeof node === "string" ? node : key;
};

describe("Werkstatt vorn/hinten", () => {
  it("benennt Reifen und Beläge nach Position", () => {
    expect(partName(t, "tires", null, "front")).toBe("Vorderreifen");
    expect(partName(t, "brake_pads", null, "rear")).toBe("Bremsbeläge hinten");
    expect(partName(t, "tires", "GP 5000", "rear")).toBe("GP 5000 (hinten)");
    expect(partName(t, "chain", null, null)).toBe("Kette");
  });

  it("nennt die Aufgabe mit Position", () => {
    expect(taskTitle(t, "tires", "check", "rear")).toBe("Hinterreifen prüfen");
    expect(taskTitle(t, "brake_pads", "check", "front")).toBe("Bremsbeläge vorn prüfen");
    expect(taskTitle(t, "chain", "lube")).toBe("Kette reinigen und ölen");
    expect(taskTitle(t, "chain", "lube", null, "hot_wax")).toBe("Kette nachwachsen");
    expect(taskTitle(t, "chain", "lube", null, "oil")).toBe("Kette reinigen und ölen");
  });
});

import { usedRemaining } from "./workshop";
import type { WorkshopTask } from "../types";

describe("Werkstatt große Zahlen", () => {
  const base: WorkshopTask = {
    task: "check", state: "ok", share: 0.64, km_driven: 640, km_effective: 640, km_gravel: 0, km_rain: 0,
    hours: 0, days: 30, interval: { km: 1000 }, catalog_interval: { km: 1000 }, effective: true,
    rain_triggered: false, quest: true, snoozed: false,
  };
  it("zeigt gefahrene km und Rest in Prozent", () => {
    expect(usedRemaining(base)).toEqual({ value: 640, unit: "km", remaining: 36 });
  });
  it("überfällig = 0 % übrig", () => {
    expect(usedRemaining({ ...base, share: 1.2, km_driven: 1200, km_effective: 1200 }).remaining).toBe(0);
  });
  it("nimmt Monate, wenn nur ein Zeit-Intervall gilt", () => {
    const u = usedRemaining({ ...base, share: 0.5, km_driven: 0, km_effective: 0, days: 45.65, interval: { months: 3 } });
    expect(u.unit).toBe("months");
    expect(u.value).toBe(1.5);
    expect(u.remaining).toBe(50);
  });
});
