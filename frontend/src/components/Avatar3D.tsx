// 3D-Avatar: Fahrer + Rad in der Standpose (hinter dem Rad, Hand auf Sattel und Lenker),
// zusammengesetzt aus den GLB-Teilen unter public/models/ (art/3d/export_glb.py).
// WAS geladen/gefärbt wird, entscheidet avatar3d.ts (rein, getestet) — hier nur three.js.
//
// Zusammenbau: base.glb bringt Skelett + Körper + Pose-Clip; jedes getragene Teil kommt
// als eigene Datei mit demselben Skelett und wird per Knochen-NAMEN ans Basis-Skelett
// gebunden. Geladen wird nur, was die Figur trägt (Karte/Handy!), jede Datei nur einmal.
//
// Performance (Pi-Build + schwächere Handys): frameloop="demand" — die Pose ist statisch,
// gezeichnet wird nur nach einer Änderung oder beim Drehen; kein Postprocessing.

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Canvas, useThree } from "@react-three/fiber";
import * as THREE from "three";
// Bewusst NICHT @react-three/drei: Für die eine Drehsteuerung musste Rollup das ganze
// drei-Paket einlesen — der Frontend-Build auf dem Pi (Heap 512 MB) lief damit in einen
// Out-of-Memory (gemessen 02.10.2026). three bringt die Steuerung selbst mit.
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader, type GLTF } from "three/examples/jsm/loaders/GLTFLoader.js";
import { clone as cloneSkinned } from "three/examples/jsm/utils/SkeletonUtils.js";
import {
  blenderToThree,
  BODY_PRESETS,
  bodyInfluences,
  designColorsFor,
  hiddenZones,
  variantVisible,
  wornItems,
  type AvatarLook,
  type AvatarManifest,
  type DesignColors,
} from "../avatar3d";

const MODELS = `${import.meta.env.BASE_URL}models/`;
const loader = new GLTFLoader();
const gltfCache = new Map<string, Promise<GLTF>>();
let manifestPromise: Promise<AvatarManifest> | null = null;

function loadGltf(path: string): Promise<GLTF> {
  let p = gltfCache.get(path);
  if (!p) {
    p = loader.loadAsync(MODELS + path);
    p.catch(() => gltfCache.delete(path)); // beim nächsten Versuch neu laden
    gltfCache.set(path, p);
  }
  return p;
}

function loadManifest(): Promise<AvatarManifest> {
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

interface Built {
  root: THREE.Group;
  dispose: () => void;
}

function buildAvatar(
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
    if (isSkinned(o)) o.frustumCulled = false; // Hülle passt nach dem Posen nicht mehr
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

// Karte: Kamera aus der Blickrichtung der Ansicht so weit zurücksetzen, dass Figur UND Rad
// komplett ins kleine Marker-Bild passen (Hüllkugel) — unabhängig von Körperbau, Helm, Figur.
function FitCamera({ object, from, to }: { object: THREE.Object3D | null; from: [number, number, number]; to: [number, number, number] }) {
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;
  const size = useThree((s) => s.size);
  const invalidate = useThree((s) => s.invalidate);
  useLayoutEffect(() => {
    if (!object || size.width === 0 || size.height === 0) return;
    object.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(object);
    if (box.isEmpty()) return;
    const sphere = box.getBoundingSphere(new THREE.Sphere());
    const vHalf = THREE.MathUtils.degToRad(camera.fov / 2);
    const hHalf = Math.atan(Math.tan(vHalf) * (size.width / size.height));
    const dist = (sphere.radius * 1.05) / Math.sin(Math.min(vHalf, hHalf));
    const dir = new THREE.Vector3(...from).sub(new THREE.Vector3(...to)).normalize();
    camera.position.copy(sphere.center).addScaledVector(dir, dist);
    camera.lookAt(sphere.center);
    camera.updateProjectionMatrix();
    invalidate();
  }, [object, camera, size.width, size.height, invalidate, from, to]);
  return null;
}

// Editor: mit der Maus/dem Finger drehen; gezeichnet wird nur bei Bewegung (frameloop demand).
function Orbit({ target }: { target: [number, number, number] }) {
  const camera = useThree((s) => s.camera);
  const dom = useThree((s) => s.gl.domElement);
  const invalidate = useThree((s) => s.invalidate);
  useEffect(() => {
    const controls = new OrbitControls(camera, dom);
    controls.target.set(...target);
    controls.enablePan = false;
    controls.minDistance = 1.4;
    controls.maxDistance = 5;
    controls.maxPolarAngle = Math.PI * 0.53;
    controls.update();
    const redraw = () => invalidate();
    controls.addEventListener("change", redraw);
    invalidate();
    return () => {
      controls.removeEventListener("change", redraw);
      controls.dispose();
    };
  }, [camera, dom, invalidate, target]);
  return null;
}

function Redraw({ token }: { token: unknown }) {
  const invalidate = useThree((s) => s.invalidate);
  useEffect(() => {
    invalidate();
  }, [token, invalidate]);
  return null;
}

const VIEW = {
  editor: { position: [1.5, 1.35, 2.85] as [number, number, number], fov: 34, target: [0, 0.82, 0.12] as [number, number, number] },
  map: { position: [1.7, 2.35, 3.1] as [number, number, number], fov: 30, target: [0, 0.72, 0.15] as [number, number, number] },
};

export default function Avatar3D({ look, variant = "editor" }: { look: AvatarLook | null; variant?: "editor" | "map" }) {
  const [built, setBuilt] = useState<Built | null>(null);
  const [error, setError] = useState<string | null>(null);
  const current = useRef<Built | null>(null);
  const lookKey = look ? JSON.stringify(look) : "";

  useEffect(() => {
    if (!look) return;
    let alive = true;
    (async () => {
      try {
        const manifest = await loadManifest();
        const fig = manifest.figures[look.figure];
        const keys = wornItems(look, fig.items);
        const [base, bike, ...parts] = await Promise.all([
          loadGltf(fig.base),
          loadGltf(manifest.bike.file),
          ...keys.map((k) => loadGltf(`avatar/${look.figure}/${k}.glb`)),
        ]);
        if (!alive) return;
        const next = buildAvatar(manifest, look, base, Object.fromEntries(keys.map((k, i) => [k, parts[i]])), bike);
        const prev = current.current;
        current.current = next;
        setBuilt(next);
        setError(null);
        prev?.dispose();
      } catch (e) {
        if (alive) setError(e instanceof Error ? e.message : String(e));
      }
    })();
    return () => {
      alive = false;
    };
    // lookKey fasst look inhaltlich zusammen — neue Objekt-Identität allein baut nicht neu
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lookKey]);

  useEffect(
    () => () => {
      current.current?.dispose();
      current.current = null;
    },
    [],
  );

  const view = VIEW[variant];
  return (
    <div className={`sq-avatar3d sq-avatar3d-${variant}`} aria-label={variant === "editor" ? "3D-Ansicht deiner Figur" : undefined} aria-hidden={variant === "map" ? true : undefined}>
      <Canvas
        frameloop="demand"
        dpr={[1, 1.75]}
        camera={{ position: view.position, fov: view.fov, near: 0.05, far: 50 }}
        gl={{ antialias: true, alpha: true }}
        onCreated={({ gl }) => {
          gl.toneMapping = THREE.NeutralToneMapping;
        }}
        style={{ background: "transparent" }}
      >
        <hemisphereLight args={["#c9d2ff", "#1a1a24", 1.1]} />
        <directionalLight position={[1.2, 2.2, 1.6]} intensity={2.2} color="#fff2e6" />
        <directionalLight position={[-1.8, 1.4, -1.2]} intensity={1.4} color="#34d9ff" />
        <directionalLight position={[-0.5, 0.4, 2.5]} intensity={0.6} color="#b16bff" />
        {variant === "editor" ? (
          <Orbit target={view.target} />
        ) : (
          <FitCamera object={built?.root ?? null} from={view.position} to={view.target} />
        )}
        {built && <primitive object={built.root} />}
        <Redraw token={built} />
      </Canvas>
      {!built && !error && <div className="sq-avatar3d-status">3D-Figur lädt…</div>}
      {error && variant === "editor" && <div className="sq-avatar3d-status">3D-Figur nicht verfügbar ({error})</div>}
    </div>
  );
}
