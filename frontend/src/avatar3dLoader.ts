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
  COVERING_SLOTS,
  designColorsFor,
  gearTint,
  hiddenZones,
  LENS_LOOK,
  uncoveredTriangles,
  variantVisible,
  wornItems,
  type AvatarLook,
  type AvatarManifest,
  type ClipInfo,
  type DesignColors,
  type Motion,
} from "./avatar3d";
import { TriangleGrid } from "./triangleGrid";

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

// ---------------------------------------------------------------- Stoff
// Kleidung als Stoff statt als glatte Farbfläche (Wunsch „fast fotorealistisch“, 02.12.2026):
// - Sheen: der samtige Rand-Glanz echter Textilien (MeshPhysicalMaterial)
// - feines Strickbild als zweite, gekachelte Normal-Map über der des Kleidungsstücks (Nähte,
//   Falten). Nur bei Teilen mit eigener Normal-Map (art/3d/clothes_hires.py) — die groben
//   haben keine Tangenten-UVs dafür.
const FABRIC_DETAIL_REPEAT = 60; // UV 0..1 ≈ 0,9 m Stoff → Kachel ≈ 1,5 cm, Masche ≈ 2 mm
const FABRIC_DETAIL_SCALE = 0.35;
let fabricDetail: THREE.Texture | null = null;
let fabricDetailPromise: Promise<THREE.Texture | null> | null = null;

/** Vor dem Zusammenbau laden: der Editor zeichnet nur auf Anforderung neu — eine erst danach
 *  fertige Textur bliebe schwarz (= schräg gekippte Normalen, „Facetten“ im Stoff). */
export function loadFabricDetail(): Promise<THREE.Texture | null> {
  if (!fabricDetailPromise) {
    fabricDetailPromise = new THREE.TextureLoader()
      .loadAsync(MODELS + "fabric/knit_n.png")
      .then((t) => {
        t.wrapS = t.wrapT = THREE.RepeatWrapping;
        t.colorSpace = THREE.NoColorSpace;
        t.anisotropy = 4;
        fabricDetail = t;
        return t;
      })
      .catch(() => null); // ohne Strickbild geht es auch
  }
  return fabricDetailPromise;
}

function fabricMaterial(src: THREE.MeshStandardMaterial, colors: DesignColors): THREE.MeshPhysicalMaterial {
  const m = new THREE.MeshPhysicalMaterial({
    name: src.name,
    map: src.map,
    normalMap: src.normalMap,
    normalScale: src.normalScale.clone(),
    side: src.side,
    roughness: 0.82,
    metalness: 0,
    sheen: 1,
    sheenRoughness: 0.6,
    sheenColor: new THREE.Color(colors.main).lerp(new THREE.Color("#ffffff"), 0.2),
  });
  m.userData = { ...src.userData };
  return m;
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
  const detail = mat.normalMap ? fabricDetail : null;
  mat.onBeforeCompile = (shader) => {
    if (detail) {
      shader.uniforms.sqDetail = { value: detail };
      shader.fragmentShader = shader.fragmentShader
        .replace("#include <common>", "#include <common>\nuniform sampler2D sqDetail;")
        .replace(
          "#include <normal_fragment_maps>",
          THREE.ShaderChunk.normal_fragment_maps.replace(
            "mapN.xy *= normalScale;",
            `mapN.xy *= normalScale;
  vec3 sqD = texture2D( sqDetail, vNormalMapUv * ${FABRIC_DETAIL_REPEAT.toFixed(1)} ).xyz * 2.0 - 1.0;
  mapN = normalize( vec3( mapN.xy + sqD.xy * ${FABRIC_DETAIL_SCALE.toFixed(2)}, mapN.z ) );`,
          ),
        );
    }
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
  mat.customProgramCacheKey = () => (detail ? "sq-design-fabric" : "sq-design");
}

// ---------------------------------------------------------------- verdeckte Haut ausdünnen
// Die Haut-Zonen (hiddenZones) sind grob: Trapez und Schulterdach hängen am Hals-Knochen und
// bleiben als Zone „neck“ sichtbar, obwohl Trikot/Shirt sie bedecken — schon in der Editor-
// Pose stachen sie durch den Stoff („löchrig an den Schultern“, 02.12.2026), ebenso einzelne
// Oberarm-Flächen am Ärmelende. Darum hier je Dreieck: liegt jede Ecke unter einem eng
// anliegenden Teil, wird es nicht gezeichnet. Gemessen in der Bind-Pose (Haut und Kleidung
// teilen Skelett und Morph-Ziele, die Verdeckung bleibt beim Posen erhalten).

const COVER_OUT = 0.05; // Stoff höchstens so weit über der Haut (T-Shirt 12 mm + weiter Ärmel)
// Kopf und Hände nie ausdünnen: Kinn-/Kiefer-Normalen zeigen auf den Kragen — von unten sähe
// man sonst in den Kopf.
const NEVER_THIN = new Set(["SQ_Skin_head", "SQ_Skin_hand"]);
const COVER_IN = 0.02; // Haut sticht schon in der Ruhepose so weit durch den Stoff (gemessen ≤ 10 mm am Ärmel)
// Verdeckte Ecken der übrigen Dreiecke (am Saum/Ärmelende, halb drunter) so weit nach innen:
// sonst ragte die Spitze eines groben Dreiecks seitlich durch den Ärmel.
const COVER_SINK = 0.008;

/** Vertex-Positionen in Bind-Raum (Skelett-Ruhelage) inkl. aktiver Morph-Ziele. */
function bindPositions(mesh: THREE.SkinnedMesh): Float32Array {
  const g = mesh.geometry;
  const pos = g.attributes.position;
  const out = new Float32Array(pos.count * 3);
  const morphs = g.morphAttributes.position ?? [];
  const infl = mesh.morphTargetInfluences ?? [];
  const v = new THREE.Vector3();
  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i);
    for (let k = 0; k < morphs.length; k++) {
      const w = infl[k] ?? 0;
      if (!w) continue;
      const m = morphs[k];
      if (g.morphTargetsRelative) {
        v.x += m.getX(i) * w;
        v.y += m.getY(i) * w;
        v.z += m.getZ(i) * w;
      } else {
        v.x += (m.getX(i) - pos.getX(i)) * w;
        v.y += (m.getY(i) - pos.getY(i)) * w;
        v.z += (m.getZ(i) - pos.getZ(i)) * w;
      }
    }
    v.applyMatrix4(mesh.bindMatrix).toArray(out, i * 3);
  }
  return out;
}

/** Blendet Haut-Dreiecke aus, die vollständig unter Kleidung liegen. Gibt die neu angelegten
 *  Geometrien zurück (die Originale gehören dem GLTF-Cache und bleiben unberührt). */
function hideCoveredSkin(skins: THREE.SkinnedMesh[], garments: THREE.SkinnedMesh[]): THREE.BufferGeometry[] {
  if (!skins.length || !garments.length) return [];
  const targets = garments.map((g) => ({ pos: bindPositions(g), index: g.geometry.index?.array ?? null }));
  const box = new THREE.Box3();
  for (const t of targets) box.union(new THREE.Box3().setFromBufferAttribute(new THREE.BufferAttribute(t.pos, 3)));
  box.expandByScalar(COVER_IN);
  const grid = new TriangleGrid(targets);
  const p = new THREE.Vector3();
  const n = new THREE.Vector3();
  const made: THREE.BufferGeometry[] = [];
  for (const skin of skins) {
    const g = skin.geometry;
    const normal = g.attributes.normal;
    if (!g.index || !normal) continue;
    const pos = bindPositions(skin);
    const nm = new THREE.Matrix3().getNormalMatrix(skin.bindMatrix);
    const covered = new Array<boolean>(normal.count).fill(false);
    const sink = new Float32Array(normal.count); // wie weit die Ecke nach innen muss
    let any = false;
    for (let i = 0; i < normal.count; i++) {
      p.fromArray(pos, i * 3);
      if (!box.containsPoint(p)) continue;
      n.fromBufferAttribute(normal, i).applyMatrix3(nm).normalize();
      // nach außen: Stoff liegt darüber …
      let hit = grid.nearest(p, n, COVER_OUT) !== null;
      sink[i] = COVER_SINK;
      if (!hit) {
        // … oder die Haut steckt schon (knapp) außerhalb des Stoffs → unter ihn zurückziehen
        const below = grid.nearest(p, n.negate(), COVER_IN);
        hit = below !== null;
        if (below !== null) sink[i] = below + COVER_SINK;
      }
      covered[i] = hit;
      any ||= hit;
    }
    if (!any) continue;
    const keep = uncoveredTriangles(g.index.array, covered);
    const thinned = g.clone();
    thinned.setIndex(keep);
    const lp = thinned.attributes.position;
    for (let i = 0; i < lp.count; i++) {
      if (!covered[i]) continue;
      n.fromBufferAttribute(normal, i).normalize().multiplyScalar(sink[i]);
      lp.setXYZ(i, lp.getX(i) - n.x, lp.getY(i) - n.y, lp.getZ(i) - n.z);
    }
    skin.geometry = thinned;
    made.push(thinned);
    if (!keep.length) skin.visible = false;
  }
  return made;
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
  const [base, bike, , ...parts] = await Promise.all([
    loadGltf(fig.base),
    withBike ? loadGltf(manifest.bike.file) : Promise.resolve(null),
    loadFabricDetail(),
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
      if (colors) {
        const fabric = fabricMaterial(mat, colors);
        owned[owned.indexOf(mat)] = fabric;
        mat.dispose();
        o.material = fabric;
        applyDesign(fabric, colors);
      }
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

  const skins: THREE.SkinnedMesh[] = [];
  const garments: THREE.SkinnedMesh[] = [];
  root.traverse((o) => {
    if (!isSkinned(o) || !o.visible || Array.isArray(o.material)) return;
    if (o.material.name.startsWith("SQ_Skin_")) {
      if (!NEVER_THIN.has(o.material.name)) skins.push(o);
    } else if (COVERING_SLOTS.has(String(o.userData.sqSlot))) garments.push(o);
  });
  const ownedGeometry = hideCoveredSkin(skins, garments);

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
      ownedGeometry.forEach((g) => g.dispose());
    },
  };
}
