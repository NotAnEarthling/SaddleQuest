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
  designColorsFor,
  gearTint,
  hiddenZones,
  LENS_LOOK,
  variantVisible,
  wornItems,
  type AvatarLook,
  type AvatarManifest,
  type DesignColors,
} from "./avatar3d";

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
}

export async function loadAvatar(look: AvatarLook): Promise<Built> {
  const manifest = await loadManifest();
  const fig = manifest.figures[look.figure];
  const keys = wornItems(look, fig.items);
  const [base, bike, ...parts] = await Promise.all([
    loadGltf(fig.base),
    loadGltf(manifest.bike.file),
    ...keys.map((k) => loadGltf(`avatar/${look.figure}/${k}.glb`)),
  ]);
  return buildAvatar(manifest, look, base, Object.fromEntries(keys.map((k, i) => [k, parts[i]])), bike);
}

export function buildAvatar(
  manifest: AvatarManifest,
  look: AvatarLook,
  base: GLTF,
  items: Record<string, GLTF>,
  bike: GLTF,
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
      mat.color.set(look.hairColor);
      mat.vertexColors = true;
      mat.transparent = true;
      mat.depthWrite = false;
    } else if (kind === "hair") {
      mat.color.set(look.hairColor);
      mat.transparent = false; // Alpha-Test statt Blending: keine Sortierfehler zwischen Strähnen
      mat.alphaTest = 0.45;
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

  // Standpose aus dem Clip (ein Schlüsselbild) — die Teile hängen am selben Skelett.
  const clip = base.animations[0];
  const mixer = clip ? new THREE.AnimationMixer(avatar) : null;
  if (mixer && clip) {
    mixer.clipAction(clip).play();
    mixer.update(0);
  }

  // Rad: Standard-Varianten, Lenker passend zur Pose (die Hand greift dessen Griff)
  const bikeScene = bike.scene.clone(true);
  const choice = { ...manifest.bike.variants.default, bar: fig.stand_bike.bar };
  bikeScene.traverse((o) => {
    if (o.name.startsWith("SQ_V_")) o.visible = variantVisible(o.name, choice);
  });
  bikeScene.position.set(...blenderToThree(fig.stand_bike.bike_offset));
  bikeScene.scale.setScalar(fig.stand_bike.bike_scale);
  root.add(bikeScene);

  return {
    root,
    dispose: () => {
      mixer?.stopAllAction();
      owned.forEach((m) => m.dispose());
    },
  };
}
