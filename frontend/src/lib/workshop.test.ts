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
