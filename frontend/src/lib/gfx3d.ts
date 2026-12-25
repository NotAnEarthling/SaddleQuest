// Gemeinsame Bildqualität der 3D-Figur (Editor, Dashboard-Spiegel, Karte, Widget-Porträt).
//
// Drei Techniken, die ohne neue Modelle und ohne Postprocessing auskommen (Pi-Build,
// schwache Handys, Karten-Layer im geteilten MapLibre-GL-Kontext):
//
// 1. Umgebungslicht (IBL): eine einmal vorberechnete Studio-Umgebung (RoomEnvironment →
//    PMREM), je Material gesetzt (setEnvironment). Ohne sie hat Metall (Rahmen, Helm, Kurbel; metalness 0,85) nichts, was sich
//    darin spiegeln könnte, und wirkt dunkel/plastikhaft. Erst damit lesen sich auch die
//    Rauheitswerte (Lack glänzt, Gummi matt).
// 2. Weicher Schatten + Kontaktschatten: das Hauptlicht wirft einen weichen PCF-Schatten auf
//    einen unsichtbaren Boden (ShadowMaterial), dazu ein weicher dunkler Fleck direkt unter
//    Rad/Füßen (Kontakt-Verdunklung). Die Figur steht damit, statt zu schweben.
// 3. Fresnel-Kantenlicht: helle Silhouette in Akzent-Cyan, löst die Figur vom Hintergrund
//    (Karte!) und passt zum „cyber cycling“-Stil.
//
// Vorher/Nachher: gfxLevel() / setGfxLevel() (Einstellungen + Knopf im Editor). „classic“
// ist exakt der alte Look (Lichter, keine Umgebung, kein Schatten, kein Kantenlicht).

import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";

export type GfxLevel = "rich" | "classic";

const STORAGE_KEY = "sq-gfx";
export const GFX_EVENT = "sq-gfx-change";

export function gfxLevel(): GfxLevel {
  try {
    return localStorage.getItem(STORAGE_KEY) === "classic" ? "classic" : "rich";
  } catch {
    return "rich";
  }
}

export function setGfxLevel(level: GfxLevel): void {
  try {
    localStorage.setItem(STORAGE_KEY, level);
  } catch {
    /* privater Modus: gilt dann nur bis zum Neuladen */
  }
  window.dispatchEvent(new Event(GFX_EVENT));
}

/** Ruft fn bei jedem Wechsel der Grafikstufe auf; gibt die Abmeldung zurück. */
export function onGfxChange(fn: (level: GfxLevel) => void): () => void {
  const h = () => fn(gfxLevel());
  window.addEventListener(GFX_EVENT, h);
  return () => window.removeEventListener(GFX_EVENT, h);
}

// ---------------------------------------------------------------- Abstimmung
// Werte per Vorher/Nachher-Render gegen den alten Look abgestimmt: Umgebung nur als
// Spiegelung/Grundhelligkeit, das Himmelslicht wird dafür zurückgenommen, damit Haut und
// Stoff nicht heller werden als vorher.
export const GFX = {
  envIntensity: 0.8,
  envNonMetal: 0.2, // Haut/Stoff/Haar: Umgebung nur gedämpft, sonst wirken sie blass und flach
  hemiRich: 0.85, // statt 1,1 — die Umgebung liefert jetzt einen Teil der Grundhelligkeit
  rimColor: "#7fe8ff", // aufgehelltes Akzent-Cyan (--color-accent-2 #34d9ff)
  rimStrength: 0.22,
  rimPower: 3.0,
  shadowOpacity: 0.32,
  contactOpacity: 0.55,
  shadowMapSize: 1024,
} as const;

// ---------------------------------------------------------------- 1. Umgebung
const envCache = new WeakMap<THREE.WebGLRenderer, THREE.Texture>();

/** Vorberechnete Studio-Umgebung für diesen Renderer (einmal je Renderer, gecacht). */
export function studioEnvironment(renderer: THREE.WebGLRenderer): THREE.Texture {
  let tex = envCache.get(renderer);
  if (!tex) {
    const pmrem = new THREE.PMREMGenerator(renderer);
    const room = new RoomEnvironment();
    tex = pmrem.fromScene(room, 0.04).texture;
    room.dispose();
    pmrem.dispose();
    envCache.set(renderer, tex);
  }
  return tex;
}

export function disposeStudioEnvironment(renderer: THREE.WebGLRenderer): void {
  envCache.get(renderer)?.dispose();
  envCache.delete(renderer);
}

// ---------------------------------------------------------------- Lichter
/** Hüllquader der Figur ohne den Boden (SQ_Ground), in Welt-Koordinaten. */
export function figureBox(object: THREE.Object3D, out = new THREE.Box3()): THREE.Box3 {
  object.updateMatrixWorld(true);
  out.makeEmpty();
  const skip = (o: THREE.Object3D) => o.name === "SQ_Ground";
  const walk = (o: THREE.Object3D) => {
    if (skip(o)) return;
    if ((o as THREE.Mesh).isMesh) out.expandByObject(o, false);
    for (const c of o.children) walk(c);
  };
  walk(object);
  return out;
}

export interface StudioLights {
  group: THREE.Group;
  hemi: THREE.HemisphereLight;
  key: THREE.DirectionalLight;
  /** Schattenkamera des Hauptlichts auf die Figur ausrichten (nach jedem Neuaufbau). */
  fit: (object: THREE.Object3D) => void;
  setLevel: (level: GfxLevel) => void;
}

const KEY_DIR = new THREE.Vector3(1.2, 2.2, 1.6).normalize();

/** Das gemeinsame Licht aller 3D-Ansichten (warmes Haupt-, Cyan-Gegen-, Lila-Fülllicht). */
export function studioLights(opts: { hemiSky?: string; cyan?: number } = {}): StudioLights {
  const group = new THREE.Group();
  const hemi = new THREE.HemisphereLight(opts.hemiSky ?? "#dfe3f5", "#1a1a24", 1.1);
  const key = new THREE.DirectionalLight("#fff2e6", 2.2);
  key.position.copy(KEY_DIR);
  const cyan = new THREE.DirectionalLight("#34d9ff", opts.cyan ?? 0.7);
  cyan.position.set(-1.8, 1.4, -1.2);
  const purple = new THREE.DirectionalLight("#b16bff", 0.6);
  purple.position.set(-0.5, 0.4, 2.5);
  group.add(hemi, key, key.target, cyan, purple);

  key.shadow.mapSize.set(GFX.shadowMapSize, GFX.shadowMapSize);
  key.shadow.bias = -0.0005;
  key.shadow.normalBias = 0.01;
  key.shadow.radius = 4;

  const box = new THREE.Box3();
  const sphere = new THREE.Sphere();
  const fit = (object: THREE.Object3D) => {
    figureBox(object, box);
    if (box.isEmpty()) return;
    box.getBoundingSphere(sphere);
    const r = sphere.radius * 1.15;
    key.target.position.copy(sphere.center);
    key.position.copy(sphere.center).addScaledVector(KEY_DIR, r * 3);
    const cam = key.shadow.camera;
    cam.left = -r;
    cam.right = r;
    cam.top = r;
    cam.bottom = -r;
    cam.near = r * 0.5;
    cam.far = r * 5;
    cam.updateProjectionMatrix();
    key.target.updateMatrixWorld();
  };
  const setLevel = (level: GfxLevel) => {
    const rich = level === "rich";
    hemi.intensity = rich ? GFX.hemiRich : 1.1;
    key.castShadow = rich;
  };
  setLevel(gfxLevel());
  return { group, hemi, key, fit, setLevel };
}

/** Umgebung je Material setzen (nicht scene.environment: dann ignoriert three.js die
 *  envMapIntensity der Materialien und Haut/Stoff würden genauso stark aufgehellt wie Metall).
 *  Spiegelungen gehören vor allem aufs Metall; nicht-metallische Flächen bekommen nur einen
 *  kleinen Teil (Grundhelligkeit), damit Hauttöne ihren Kontrast behalten. */
export function setEnvironment(mats: readonly THREE.Material[], env: THREE.Texture | null): void {
  for (const m of mats) {
    const std = m as THREE.MeshStandardMaterial;
    if (!std.isMeshStandardMaterial) continue;
    if ((std.envMap === null) !== (env === null)) std.needsUpdate = true;
    std.envMap = env;
    std.envMapIntensity = GFX.envIntensity * (std.metalness >= 0.5 ? 1 : GFX.envNonMetal);
  }
}

/** Die Umgebung, die zur Stufe gehört (rich: Studio, classic: keine). */
export function environmentFor(renderer: THREE.WebGLRenderer, level: GfxLevel): THREE.Texture | null {
  return level === "rich" ? studioEnvironment(renderer) : null;
}

// ---------------------------------------------------------------- 2. Boden + Kontaktschatten
let contactTexture: THREE.Texture | null = null;

/** Weicher radialer Fleck (Mitte dunkel, Rand transparent), einmal erzeugt. */
function contactBlobTexture(): THREE.Texture {
  if (contactTexture) return contactTexture;
  const size = 128;
  const data = new Uint8Array(size * size * 4);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const dx = (x + 0.5) / size - 0.5;
      const dy = (y + 0.5) / size - 0.5;
      const d = Math.min(1, Math.hypot(dx, dy) * 2);
      // weich auslaufend: (1 − d²)³ — kein harter Rand, dunkelster Punkt in der Mitte
      const a = Math.pow(Math.max(0, 1 - d * d), 3);
      const i = (y * size + x) * 4;
      data[i] = data[i + 1] = data[i + 2] = 0;
      data[i + 3] = Math.round(a * 255);
    }
  }
  const tex = new THREE.DataTexture(data, size, size, THREE.RGBAFormat);
  tex.needsUpdate = true;
  tex.magFilter = THREE.LinearFilter;
  tex.minFilter = THREE.LinearFilter;
  contactTexture = tex;
  return tex;
}

export interface Ground {
  group: THREE.Group;
  setLevel: (level: GfxLevel) => void;
  dispose: () => void;
}

/** Unsichtbarer Schattenfänger + Kontaktfleck, passend unter `object` (y = 0 ist Boden). */
export function makeGround(object: THREE.Object3D): Ground {
  const box = figureBox(object);
  const size = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());
  const group = new THREE.Group();
  group.name = "SQ_Ground";

  const span = Math.max(size.x, size.z, 0.6);
  const catcherGeo = new THREE.PlaneGeometry(span * 3, span * 3);
  const catcherMat = new THREE.ShadowMaterial({ opacity: GFX.shadowOpacity, depthWrite: false });
  const catcher = new THREE.Mesh(catcherGeo, catcherMat);
  catcher.rotation.x = -Math.PI / 2;
  catcher.position.set(center.x, 0.001, center.z);
  catcher.receiveShadow = true;
  catcher.renderOrder = -1;

  // Kontaktfleck: so lang/breit wie die Aufstandsfläche (Rad: lang und schmal, Füße: rund)
  const blobGeo = new THREE.PlaneGeometry(1, 1);
  const blobMat = new THREE.MeshBasicMaterial({
    map: contactBlobTexture(),
    transparent: true,
    opacity: GFX.contactOpacity,
    depthWrite: false,
    toneMapped: false,
  });
  const blob = new THREE.Mesh(blobGeo, blobMat);
  blob.rotation.x = -Math.PI / 2;
  blob.position.set(center.x, 0.002, center.z);
  blob.scale.set(Math.max(size.x * 1.05, 0.35), Math.max(size.z * 1.05, 0.35), 1);
  blob.renderOrder = -1;

  for (const m of [catcher, blob]) {
    m.frustumCulled = false; // Karten-Layer: geteilte Projektionsmatrix (s. avatar3dLoader)
    m.castShadow = false;
  }
  group.add(catcher, blob);

  const setLevel = (level: GfxLevel) => {
    group.visible = level === "rich";
  };
  setLevel(gfxLevel());
  return {
    group,
    setLevel,
    dispose: () => {
      catcherGeo.dispose();
      catcherMat.dispose();
      blobGeo.dispose();
      blobMat.dispose();
    },
  };
}

// ---------------------------------------------------------------- 3. Kantenlicht + Blickpunkt
/** Gemeinsame Uniforms einer Figur (alle ihre Materialien teilen dieselben Objekte). */
export interface GfxUniforms {
  /** Augpunkt im Blickraum. 0 bei normaler Kamera; der Karten-Layer setzt ihn je Bild,
   *  weil dort die ganze Transformation in der Projektionsmatrix steckt (Blickraum =
   *  Szenenraum, vViewPosition zeigt dann nicht mehr zur Kamera). */
  sqEye: { value: THREE.Vector3 };
  sqRim: { value: number };
  sqRimColor: { value: THREE.Color };
}

export function makeGfxUniforms(): GfxUniforms {
  return {
    sqEye: { value: new THREE.Vector3() },
    sqRim: { value: gfxLevel() === "rich" ? GFX.rimStrength : 0 },
    sqRimColor: { value: new THREE.Color(GFX.rimColor) },
  };
}

export function setRimLevel(u: GfxUniforms, level: GfxLevel): void {
  u.sqRim.value = level === "rich" ? GFX.rimStrength : 0;
}

const LIGHTS_BEGIN = THREE.ShaderChunk.lights_fragment_begin.replace(
  "normalize( vViewPosition )",
  "normalize( vViewPosition + sqEye )",
);

/** Fresnel-Kantenlicht + korrigierten Blickpunkt in ein Standard-Material einbauen.
 *  Verkettet sich mit einem vorhandenen onBeforeCompile (Design-Maske). */
export function addRim(mat: THREE.Material, u: GfxUniforms): void {
  if (!(mat as THREE.MeshStandardMaterial).isMeshStandardMaterial) return;
  const prev = mat.onBeforeCompile;
  const prevKey = mat.customProgramCacheKey();
  mat.onBeforeCompile = (shader, renderer) => {
    prev.call(mat, shader, renderer);
    shader.uniforms.sqEye = u.sqEye;
    shader.uniforms.sqRim = u.sqRim;
    shader.uniforms.sqRimColor = u.sqRimColor;
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\nuniform vec3 sqEye;\nuniform float sqRim;\nuniform vec3 sqRimColor;")
      .replace("#include <lights_fragment_begin>", LIGHTS_BEGIN)
      .replace(
        "#include <opaque_fragment>",
        `{
  vec3 sqV = normalize( vViewPosition + sqEye );
  float sqF = pow( 1.0 - saturate( abs( dot( normal, sqV ) ) ), ${GFX.rimPower.toFixed(1)} );
  outgoingLight += sqRimColor * ( sqRim * sqF );
}
#include <opaque_fragment>`,
      );
  };
  mat.customProgramCacheKey = () => `${prevKey}|sq-rim`;
  mat.needsUpdate = true;
}

/** Augpunkt aus einer kombinierten Model-View-Projection (Karten-Layer): der Punkt, den die
 *  Matrix auf (0, 0, z, 0) abbildet — bei jeder Perspektivmatrix das Projektionszentrum. */
export function eyeFromProjection(mvp: THREE.Matrix4, out: THREE.Vector3): THREE.Vector3 {
  const inv = mvp.clone().invert();
  const h = new THREE.Vector4(0, 0, 1, 0).applyMatrix4(inv);
  if (Math.abs(h.w) < 1e-12) return out.set(0, 0, 0);
  return out.set(h.x / h.w, h.y / h.w, h.z / h.w);
}
