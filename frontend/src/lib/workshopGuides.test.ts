import { describe, expect, it } from "vitest";

import { guideFor, hasKitChoice, visibleSteps, visibleTools, WORKSHOP_GUIDES } from "./workshopGuides";

// Spiegel von MAINTENANCE_CATALOG (src/saddlequest/core/constants.py): jede
// Aufgabe, die die Werkstatt anzeigt, soll eine Anleitung haben.
const CATALOG_TASKS = [
  "chain_lube",
  "chain_check",
  "brake_pads_check",
  "tires_check",
  "tubeless_service",
  "cassette_check",
  "chainrings_check",
  "cables_check",
  "brake_fluid_service",
  "fork_service",
  "bearings_check",
  "bike_inspect",
  "custom_check",
];

describe("Wartungsanleitungen", () => {
  it("gibt es für jede Werkstatt-Aufgabe", () => {
    for (const key of CATALOG_TASKS) expect(WORKSHOP_GUIDES[key], key).toBeDefined();
    expect(Object.keys(WORKSHOP_GUIDES).sort()).toEqual([...CATALOG_TASKS].sort());
  });

  it("hat jeden Text auf Deutsch und Englisch", () => {
    for (const [key, g] of Object.entries(WORKSHOP_GUIDES)) {
      const texts = [
        ...g.steps.map((s) => s.text),
        ...g.tools.map((x) => x.name),
        ...(g.replace ?? []),
        ...(g.workshop ? [g.workshop] : []),
      ];
      for (const tx of texts) {
        expect(tx.de.trim().length, key).toBeGreaterThan(0);
        expect(tx.en.trim().length, key).toBeGreaterThan(0);
      }
    }
  });

  it("zeigt für Haushalt und Profi je mindestens drei Schritte", () => {
    for (const [key, g] of Object.entries(WORKSHOP_GUIDES)) {
      for (const kit of ["home", "pro"] as const) {
        for (const lube of ["oil", "drip_wax", "hot_wax"] as const) {
          expect(visibleSteps(g, kit, lube).length, `${key}/${kit}/${lube}`).toBeGreaterThanOrEqual(3);
          expect(visibleTools(g, kit, lube).length, `${key}/${kit}/${lube}`).toBeGreaterThan(0);
        }
      }
    }
  });

  it("filtert die Kettenpflege nach Schmierung (ohne Angabe = Öl)", () => {
    const g = guideFor("chain", "lube")!;
    const tools = (lube: Parameters<typeof visibleTools>[2]) => visibleTools(g, "home", lube).map((x) => x.tool);
    expect(tools(null)).toContain("oil");
    expect(tools(null)).not.toContain("pot");
    expect(tools("hot_wax")).toContain("pot");
    expect(tools("hot_wax")).not.toContain("oil");
    expect(tools("drip_wax")).toContain("wax");
    expect(tools("drip_wax")).not.toContain("pliers");
  });

  it("trennt Haushalts- und Profi-Werkzeug", () => {
    const g = guideFor("chain", "check")!;
    expect(hasKitChoice(g)).toBe(true);
    expect(visibleTools(g, "home", null).map((x) => x.tool)).toContain("ruler");
    expect(visibleTools(g, "pro", null).map((x) => x.tool)).toContain("chainGauge");
    expect(visibleTools(g, "pro", null).map((x) => x.tool)).not.toContain("ruler");
  });

  it("liefert für unbekannte Aufgaben nichts", () => {
    expect(guideFor("chain", "nope")).toBeNull();
  });
});
