import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

// Wächter für scripts/pack-models.mjs: Jede GLB in public/models muss mit meshoptimizer
// gepackt sein. Schlägt das fehl, wurde nach einem Blender-Export `npm run pack-models`
// vergessen (die App lädt ungepackte Modelle zwar, aber doppelt so groß).
const ROOT = join(__dirname, "..", "public", "models");

function glbs(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) return glbs(p);
    return name.endsWith(".glb") ? [p] : [];
  });
}

function glbJson(file: string): { extensionsUsed?: string[]; extensionsRequired?: string[] } {
  const buf = readFileSync(file);
  const len = buf.readUInt32LE(12);
  return JSON.parse(buf.subarray(20, 20 + len).toString("utf8"));
}

describe("3D-Modelle", () => {
  const files = glbs(ROOT);

  it("gibt es", () => {
    expect(files.length).toBeGreaterThan(10);
  });

  it("sind alle mit meshoptimizer gepackt (npm run pack-models)", () => {
    const unpacked = files.filter((f) => !(glbJson(f).extensionsUsed ?? []).includes("EXT_meshopt_compression"));
    expect(unpacked.map((f) => f.slice(ROOT.length + 1))).toEqual([]);
  });

  it("brauchen keine Erweiterung, die der Loader nicht kennt", () => {
    const known = new Set(["EXT_meshopt_compression", "KHR_mesh_quantization"]);
    const extra = files.flatMap((f) => (glbJson(f).extensionsRequired ?? []).filter((e) => !known.has(e)));
    expect([...new Set(extra)]).toEqual([]);
  });
});
