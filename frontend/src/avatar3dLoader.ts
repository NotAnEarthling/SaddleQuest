// Geteiltes Laden/Zusammensetzen des 3D-Avatars — kein React, kein DOM, darum sowohl
// vom react-three-fiber-Canvas (components/Avatar3D.tsx, Editor/Umkleide/Karten-HUD)
// als auch vom echten MapLibre-Custom-Layer (components/AvatarMapLayer.ts, Welt-Raum
// auf der Home-Karte) nutzbar, OHNE die Lade-/Färbe-/Rig-Logik zweimal zu pflegen.

import * as THREE from "three";
import { GLTFLoader, type GLTF } from "three/examples/jsm/loaders/GLTFLoader.js";
import { clone as cloneSkinned } from "three/examples/jsm/utils/SkeletonUtils.js";
import {
  blenderToThree,
  BODY_PRESETS,
  bodyInfluences,
  clipTimeScale,
  designColorsFor,
  gearTint,
  hiddenZones,
  LENS_LOOK,
  variantVisible,
  wornItems,
  type AvatarLook,
  type AvatarManifest,
  type ClipInfo,
  type DesignColors,
  type Motion,
} from "./avatar3d";
import { ENV_H, ENV_W, studioEnvPixels } from "./bikeEnv";

const MODELS = `${import.meta.env.BASE_URL}models/`;
const loader = new GLTFLoader();
const gltfCache = new Map<string, Promise<GLTF>>();
let manifestPromise: Promise<AvatarManifest> | null = null;

export function loadGltf(path: string): Promise<GLTF> {
  let p = gltfCache.get(path);
  if (!p) {
    p = loader.loadAsync(MODELS + path);
    p.catch(() => gltfCache.delete(path)); // beim nächsten Versuch neu laden
    gltfCache.set(path, p);
  }
  return p;
}

export function loadManifest(): Promise<AvatarManifest> {
  if (!manifestPromise) {
    manifestPromise = fetch(MODELS + "manifest.json").then((r) => {
      if (!r.ok) throw new Error(`manifest.json: HTTP ${r.status}`);
      return r.json() as Promise<AvatarManifest>;
    });
    manifestPromise.catch(() => {
      manifestPromise = null;
    });
  }
  return manifestPromise;
}

function isMesh(o: THREE.Object3D): o is THREE.Mesh {
  return (o as THREE.Mesh).isMesh === true;
}
function isSkinned(o: THREE.Object3D): o is THREE.SkinnedMesh {
  return (o as THREE.SkinnedMesh).isSkinnedMesh === true;
}

// Design-Maske (R = Zweitfarbe, B = Besatz, G = Akzent/Leuchten) → Farben, genau wie das
// Knoten-Material in Blender (avatar_clothes.design_material).
function applyDesign(mat: THREE.MeshStandardMaterial, colors: DesignColors) {
  if (mat.map) {
    mat.map.colorSpace = THREE.NoColorSpace; // Maske = Daten, keine Farbe
    mat.map.needsUpdate = true;
  }
  mat.color.set("#ffffff");
  mat.emissive.set(colors.accent);
  mat.emissiveIntensity = 2.2;
  const main = new THREE.Color(colors.main);
  const second = new THREE.Color(colors.second);
  const trim = new THREE.Color(colors.trim);
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.sqMain = { value: main };
    shader.uniforms.sqSecond = { value: second };
    shader.uniforms.sqTrim = { value: trim };
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\nuniform vec3 sqMain;\nuniform vec3 sqSecond;\nuniform vec3 sqTrim;")
      .replace(
        "#include <map_fragment>",
        `float sqGlow = 0.0;
#ifdef USE_MAP
  vec4 sqMask = texture2D( map, vMapUv );
  diffuseColor.rgb *= mix( mix( sqMain, sqSecond, sqMask.r ), sqTrim, sqMask.b );
  sqGlow = sqMask.g;
#endif`,
      )
      .replace("#include <emissivemap_fragment>", "#include <emissivemap_fragment>\ntotalEmissiveRadiance *= sqGlow;");
  };
  mat.customProgramCacheKey = () => "sq-design";
}

export interface Built {
  root: THREE.Group;
  dispose: () => void;
  /** Bewegungszustand + Tempo (m/s): blendet zum passenden Clip über (Standpose bleibt,
   *  solange das nie aufgerufen wird — Editor/Spiegel). */
  setMotion: (motion: Motion, speed: number) => void;
  /** Clips + Kurbel/Räder um dt Sekunden weiterdrehen. */
  update: (dt: number) => void;
  /** Tretlager in root-Koordinaten — Drehpunkt fürs Ausrichten auf der Karte. */
  pivot: THREE.Vector3;
}

let bikeEnv: THREE.DataTexture | null = null;

/** Studio-Spiegelungen fürs Rad (bikeEnv.ts) — einmal erzeugt, von allen Rädern geteilt. */
export function applyBikeEnvironment(bikeRoot: THREE.Object3D) {
  if (!bikeEnv) {
    bikeEnv = new THREE.DataTexture(studioEnvPixels(), ENV_W, ENV_H, THREE.RGBAFormat, THREE.FloatType);
    bikeEnv.mapping = THREE.EquirectangularReflectionMapping;
    bikeEnv.colorSpace = THREE.LinearSRGBColorSpace;
    bikeEnv.magFilter = THREE.LinearFilter;
    bikeEnv.needsUpdate = true;
  }
  const env = bikeEnv;
  bikeRoot.traverse((o) => {
    if (!isMesh(o)) return;
    for (const m of Array.isArray(o.material) ? o.material : [o.material]) {
      // Materialien kommen aus dem GLTF-Cache und sind zwischen Klonen geteilt — einmal reicht
      if (m instanceof THREE.MeshStandardMaterial && m.envMap !== env) {
        m.envMap = env;
        m.needsUpdate = true;
      }
    }
  });
}

const FADE_S = 0.5; // Überblendung zwischen Clips (Stand → Fahren: Figur schwingt aufs Rad)
const WHEEL_R = 0.35; // Rad-Radius in Blender-Metern (art/3d/bike_gravel.py)

export interface LoadOptions {
  /** false: ohne Rad (Charakter-Editor — das Rad wird künftig im Stall bearbeitet). */
  bike?: boolean;
  /** "editor": locker stehen ohne Rad statt der Standpose hinter dem Rad. */
  pose?: "stand" | "editor";
}

export async function loadAvatar(look: AvatarLook, opts: LoadOptions = {}): Promise<Built> {
  const manifest = await loadManifest();
  const fig = manifest.figures[look.figure];
  const keys = wornItems(look, fig.items);
  const withBike = opts.bike !== false;
  const [base, bike, ...parts] = await Promise.all([
    loadGltf(fig.base),
    withBike ? loadGltf(manifest.bike.file) : Promise.resolve(null),
    ...keys.map((k) => loadGltf(`avatar/${look.figure}/${k}.glb`)),
  ]);
  return buildAvatar(manifest, look, base, Object.fromEntries(keys.map((k, i) => [k, parts[i]])), bike, opts.pose);
}

export function buildAvatar(
  manifest: AvatarManifest,
  look: AvatarLook,
  base: GLTF,
  items: Record<string, GLTF>,
  bike: GLTF | null,
  pose: "stand" | "editor" = "stand",
): Built {
  const fig = manifest.figures[look.figure];
  const rigName = `SQ_Rig_${look.figure}`;
  const root = new THREE.Group();

  // Basis: Skelett + Körper. Das Rig steht in der Blender-Datei nicht zwingend im Ursprung
  // (F bei 5|5) → ganze Figur zurückschieben, Rad-Versatz ist relativ zum Rig.
  const avatar = cloneSkinned(base.scene) as THREE.Group;
  const rig = avatar.getObjectByName(rigName) ?? avatar;
  avatar.updateMatrixWorld(true);
  avatar.position.copy(rig.getWorldPosition(new THREE.Vector3())).negate();
  root.add(avatar);

  const bones = new Map<string, THREE.Bone>();
  avatar.traverse((o) => {
    if ((o as THREE.Bone).isBone) bones.set(o.name, o as THREE.Bone);
  });

  // Teile ans Basis-Skelett hängen (per Knochen-Name, nicht per Index — robust gegen
  // eine andere Gelenk-Reihenfolge im Export).
  for (const [key, gltf] of Object.entries(items)) {
    const part = cloneSkinned(gltf.scene);
    const partRig = part.getObjectByName(rigName) ?? part;
    part.updateMatrixWorld(true);
    const toRig = partRig.matrixWorld.clone().invert();
    const meshes: THREE.Mesh[] = [];
    part.traverse((o) => {
      if (isMesh(o)) meshes.push(o);
    });
    for (const mesh of meshes) {
      const local = toRig.clone().multiply(mesh.matrixWorld);
      rig.add(mesh);
      local.decompose(mesh.position, mesh.quaternion, mesh.scale);
      mesh.userData.sqItem = key;
      mesh.userData.sqSlot = fig.items[key]?.slot;
      if (isSkinned(mesh)) {
        const own = mesh.skeleton;
        const shared = new THREE.Skeleton(
          own.bones.map((b) => bones.get(b.name) ?? b),
          own.boneInverses,
        );
        mesh.bind(shared, mesh.bindMatrix.clone());
      }
    }
  }

  // Körperbau (Morph-Ziele — Kleidung/Haare tragen dieselben, darum passt alles mit)
  const [muscle, weight] = BODY_PRESETS[look.body];
  const influences = bodyInfluences(muscle, weight);
  const worn = wornItems(look, fig.items);
  const hidden = hiddenZones(fig.items, worn);
  const owned: THREE.Material[] = [];

  root.traverse((o) => {
    if (!isMesh(o)) return;
    // Nie Frustum-Culling: (a) die Hülle passt nach dem Posen nicht mehr zur
    // Ausgangs-Bounding-Box, (b) AvatarMapLayer.ts setzt eine geteilte (nicht
    // symmetrische) Mercator-Projektionsmatrix direkt — three.js' Culling geht von
    // einem normalen Kamera-Frustum aus und würde damit fälschlich alles wegwerfen.
    o.frustumCulled = false;
    if (o.morphTargetDictionary && o.morphTargetInfluences) {
      for (const [name, idx] of Object.entries(o.morphTargetDictionary)) {
        o.morphTargetInfluences[idx] = influences[name] ?? 0;
      }
    }
    if (Array.isArray(o.material)) return;
    const mat = (o.material as THREE.MeshStandardMaterial).clone(); // Cache-Original unberührt lassen
    owned.push(mat);
    o.material = mat;
    const kind = mat.userData.sq_kind as string | undefined;
    if (mat.name.startsWith("SQ_Skin_")) {
      mat.color.set(look.skinTone);
      o.visible = !hidden.has(mat.name.slice("SQ_Skin_".length));
    } else if (o.userData.sqSlot === "beard") {
      // Dichte steckt im Vertex-Alpha (COLOR_0) → weich auslaufende Stoppeln
      mat.color.set(look.beardColor);
      mat.vertexColors = true;
      mat.transparent = true;
      mat.depthWrite = false;
    } else if (kind === "hair") {
      // Brauen (SQ_Brows_<g> in base.glb) haben dasselbe Haar-Material, aber eigene Farbe
      mat.color.set(o.name.startsWith("SQ_Brows") ? look.browColor : look.hairColor);
      mat.transparent = false; // Alpha-Test statt Blending: keine Sortierfehler zwischen Strähnen
      // Die Haar-Materialien kommen als glTF alphaMode BLEND — der GLTFLoader schaltet dafür
      // depthWrite AUS. Ohne Tiefe malte alles danach Gezeichnete (Kopfhaut, Haarkappe) über die
      // Strähnen: genau die „Löcher“ bzw. „man sieht nur die Haarmaske“ (06.10.2026).
      mat.depthWrite = true;
      // 0,45 schnitt die weichen Strähnen-Ränder weg — übrig blieben dünne Fäden über der
      // Haarkappe („man sieht nur die Haarmaske“, 06.10.2026). Niedrigere Schwelle + Alpha-to-
      // Coverage (mit MSAA im Editor/Spiegel) glätten die Kanten statt sie hart abzuschneiden.
      mat.alphaTest = 0.25;
      mat.alphaToCoverage = true;
      mat.side = THREE.DoubleSide;
    } else if (kind === "design") {
      const colors = designColorsFor(look, String(o.userData.sqItem));
      if (colors) applyDesign(mat, colors);
    } else if (mat.userData.sq_role === "main") {
      // Zubehör (Helm-Schale, Schuh-Obermaterial, Brillenrahmen): gewählte Palettenfarbe
      const tint = gearTint(look, String(o.userData.sqItem));
      if (tint) mat.color.set(tint);
    } else if (mat.userData.sq_role === "lens" && look.lens && LENS_LOOK[look.lens]) {
      // Glastönung aus dem eigenen Kosmetik-Slot „lens“ (sonst Originalglas des Modells)
      const l = LENS_LOOK[look.lens];
      mat.color.set(l.color);
      mat.metalness = l.metalness;
      mat.roughness = l.roughness;
      mat.emissive.set(l.emissive);
      mat.emissiveIntensity = l.emissiveIntensity;
      if (l.opacity !== undefined && l.opacity < 1) {
        mat.transparent = true;
        mat.opacity = l.opacity;
        mat.depthWrite = false;
      }
    }
  });

  // Standpose (Clip mit einem Schlüsselbild) + Bewegungs-Clips — die Teile hängen am selben
  // Skelett. base.glb enthält je Figur Standpose, Idle, Ride, Push (art/3d/export_glb.py).
  const byName = new Map(base.animations.map((c) => [c.name, c]));
  const editorClip = pose === "editor" && fig.poses?.editor ? byName.get(fig.poses.editor) : undefined;
  const standClip = editorClip ?? byName.get(fig.stand_bike.action) ?? base.animations[0];
  const mixer = new THREE.AnimationMixer(avatar);
  const stand = standClip ? mixer.clipAction(standClip) : null;
  stand?.play();
  mixer.update(0);
  const actions: Partial<Record<Motion, THREE.AnimationAction>> = {};
  for (const [m, info] of Object.entries(fig.clips ?? {}) as [Motion, ClipInfo][]) {
    const c = byName.get(info.clip);
    if (c) actions[m] = mixer.clipAction(c);
  }

  // Rad: Standard-Varianten, Lenker passend zur Pose (die Hand greift dessen Griff)
  const bikeScene = bike ? bike.scene.clone(true) : new THREE.Group();
  const choice = { ...manifest.bike.variants.default, bar: fig.stand_bike.bar };
  bikeScene.traverse((o) => {
    if (o.name.startsWith("SQ_V_")) o.visible = variantVisible(o.name, choice);
  });
  if (bike) applyBikeEnvironment(bikeScene);
  bikeScene.position.set(...blenderToThree(fig.stand_bike.bike_offset));
  bikeScene.scale.setScalar(fig.stand_bike.bike_scale);
  if (bike) root.add(bikeScene);
  root.updateMatrixWorld(true);

  // Drehteile: Blender dreht sie um ihre lokale Y-Achse (vorwärts = +), glTF/three ist
  // Y-oben → dieselbe Achse ist dort lokal −Z. Pedale drehen gegen, damit sie waagrecht bleiben.
  const crank = bike ? (bikeScene.getObjectByName("SQ_Crank") ?? null) : null;
  const pedals = ["SQ_Pedal_L", "SQ_Pedal_R"].map((n) => bikeScene.getObjectByName(n)).filter(Boolean) as THREE.Object3D[];
  const wheels = ["SQ_Wheel_R", "SQ_Wheel_F"].map((n) => bikeScene.getObjectByName(n)).filter(Boolean) as THREE.Object3D[];
  const pivot = crank ? root.worldToLocal(crank.getWorldPosition(new THREE.Vector3())) : new THREE.Vector3();
  const wheelR = WHEEL_R * fig.stand_bike.bike_scale;

  let motion: Motion | null = null;
  let speed = 0;
  let current: THREE.AnimationAction | null = stand;
  let crankAngle = 0;
  let wheelAngle = 0;

  const setMotion = (m: Motion, v: number) => {
    speed = Math.max(0, v);
    const next = actions[m] ?? stand;
    if (next && next !== current) {
      next.reset().play();
      if (current) current.crossFadeTo(next, FADE_S, false);
      current = next;
    }
    motion = m;
    current?.setEffectiveTimeScale(clipTimeScale(m, fig.clips?.[m], speed));
  };

  const update = (dt: number) => {
    mixer.update(dt);
    const ride = actions.ride;
    if (motion === "ride" && ride && current === ride) {
      // Kurbel synchron zum Treten: eine Clip-Schleife = eine Umdrehung
      crankAngle = (2 * Math.PI * ride.time) / ride.getClip().duration;
    }
    if (motion === "ride" || motion === "push") wheelAngle += (speed / wheelR) * dt;
    if (crank) crank.rotation.z = -crankAngle;
    for (const p of pedals) p.rotation.z = crankAngle;
    for (const w of wheels) w.rotation.z = -wheelAngle;
  };

  return {
    root,
    setMotion,
    update,
    pivot,
    dispose: () => {
      mixer.stopAllAction();
      owned.forEach((m) => m.dispose());
    },
  };
}
