// Komprimiert die 3D-Modelle unter public/models mit meshoptimizer (gltfpack), nach jedem
// Blender-Export: `npm run pack-models` (art/3d/export_glb.py schreibt unkomprimierte GLBs).
//
// Was gltfpack hier macht — verlustarm, ohne die Gestaltung anzufassen:
//   -cc         Geometrie/Animation mit EXT_meshopt_compression packen (App: MeshoptDecoder)
//   -vpf        Positionen als float behalten (keine Rasterung → Morph-Ziele/Skinning exakt)
//   -vt 14/-vn 12  UVs mit 14, Normalen mit 12 Bit (Standard 12/8 sähe man an Haut-Glanzlichtern)
//   -af 0 -ar 16   Clips nicht neu abtasten, Rotationen mit 16 Bit
//   -kn -km -ke -kv  Knoten- und Materialnamen, extras und alle Vertex-Attribute behalten
//                  (SQ_V_*-Varianten, SQ_Anchor_*, sq_kind/sq_role, Rad-AO als COLOR_0)
// Texturen bleiben unverändert (kein -tc/-tw). Gemessen 25.12.2026: 41 → 21 MB, im
// three.js-Vergleich kein sichtbarer Unterschied.
//
// Schon gepackte Dateien werden übersprungen (erneutes Packen wäre ein zweites Quantisieren).
import { execFileSync } from "node:child_process";
import { readFileSync, readdirSync, renameSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("../public/models/", import.meta.url));
const GLTFPACK = fileURLToPath(new URL("../node_modules/gltfpack/cli.js", import.meta.url));
export const FLAGS = ["-cc", "-vpf", "-vt", "14", "-vn", "12", "-af", "0", "-ar", "16", "-kn", "-km", "-ke", "-kv"];

/** JSON-Chunk einer GLB-Datei. */
export function glbJson(buf) {
  if (buf.readUInt32LE(0) !== 0x46546c67) throw new Error("keine GLB-Datei");
  const len = buf.readUInt32LE(12);
  return JSON.parse(buf.subarray(20, 20 + len).toString("utf8"));
}

export function isPacked(buf) {
  return (glbJson(buf).extensionsUsed ?? []).includes("EXT_meshopt_compression");
}

function* glbs(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) yield* glbs(p);
    else if (name.endsWith(".glb")) yield p;
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  let before = 0, after = 0, n = 0;
  for (const file of glbs(ROOT)) {
    if (isPacked(readFileSync(file))) continue;
    const tmp = file + ".pack.glb";
    const size = statSync(file).size;
    execFileSync(process.execPath, [GLTFPACK, "-i", file, "-o", tmp, ...FLAGS], { stdio: ["ignore", "ignore", "inherit"] });
    renameSync(tmp, file);
    const packed = statSync(file).size;
    before += size; after += packed; n++;
    console.log(`${relative(ROOT, file)}: ${(size / 1e6).toFixed(2)} → ${(packed / 1e6).toFixed(2)} MB`);
  }
  console.log(n ? `${n} Dateien: ${(before / 1e6).toFixed(1)} → ${(after / 1e6).toFixed(1)} MB` : "Alles schon gepackt.");
}
