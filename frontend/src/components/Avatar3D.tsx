// 3D-Avatar: Fahrer + Rad in der Standpose (hinter dem Rad, Hand auf Sattel und Lenker) —
// im Charakter-Editor ohne Rad, locker stehend (Editor-Pose) —, zusammengesetzt aus den
// GLB-Teilen unter public/models/ (art/3d/export_glb.py).
// WAS geladen/gefärbt wird, entscheidet avatar3d.ts (rein, getestet) — hier nur three.js.
//
// Zusammenbau: base.glb bringt Skelett + Körper + Pose-Clip; jedes getragene Teil kommt
// als eigene Datei mit demselben Skelett und wird per Knochen-NAMEN ans Basis-Skelett
// gebunden. Geladen wird nur, was die Figur trägt (Karte/Handy!), jede Datei nur einmal.
//
// Performance (Pi-Build + schwächere Handys): frameloop="demand" — die Pose ist statisch,
// gezeichnet wird nur nach einer Änderung oder beim Drehen; kein Postprocessing.
// Bildqualität (Umgebungslicht, weicher Schatten, Kantenlicht): lib/gfx3d.ts.

import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Canvas, useThree } from "@react-three/fiber";
import * as THREE from "three";
// Bewusst NICHT @react-three/drei: Für die eine Drehsteuerung musste Rollup das ganze
// drei-Paket einlesen — der Frontend-Build auf dem Pi (Heap 512 MB) lief damit in einen
// Out-of-Memory (gemessen 02.10.2026). three bringt die Steuerung selbst mit.
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { loadAvatar, type Built } from "../avatar3dLoader";
import type { AvatarLook, EditorFocus } from "../avatar3d";
import { environmentFor, figureBox, studioLights, type GfxLevel } from "../lib/gfx3d";
import { useGfxLevel } from "../hooks/useGfxLevel";
import { useT } from "../i18n";

interface Goal {
  target: THREE.Vector3;
  dist: number;
}

interface Region {
  center: THREE.Vector3;
  halfH: number;
  halfW: number;
}

// Bildausschnitt je Editor-Kategorie — aus den echten Knochen der Figur (Frau ~1,60 m,
// Mann ~1,75 m, jeder Körperbau). Feedback 06.10.2026: mit festen Werten war auf dem iPad
// der Kopf abgeschnitten, und „Schuhe“ zoomte ins Rad, das vor den Beinen stand (der Editor
// zeigt die Figur jetzt ohne Rad).
function focusRegion(root: THREE.Object3D | null, focus: EditorFocus): Region {
  root?.updateMatrixWorld(true);
  const at = (name: string, fallback: [number, number, number]) => {
    const o = root?.getObjectByName(name);
    return o ? o.getWorldPosition(new THREE.Vector3()) : new THREE.Vector3(...fallback);
  };
  const head = at("head", [0, 1.55, 0]);
  const top = head.y + 0.25; // Kopfknochen sitzt am Kiefer: + Kopf + Haare/Helm
  const neck = at("neck_01", [0, 1.45, 0]);
  const pelvis = at("pelvis", [0, 0.92, 0]);
  const shoulder = Math.abs(at("upperarm_l", [0.2, 1.4, 0]).x);
  const handX = Math.max(Math.abs(at("hand_l", [0.3, 0.9, 0]).x), Math.abs(at("hand_r", [-0.3, 0.9, 0]).x));
  const footL = at("foot_l", [0.12, 0.07, 0]);
  const footR = at("foot_r", [-0.12, 0.07, 0]);
  if (focus === "bike_cockpit" || focus === "bike_wheel" || focus === "bike_brake") {
    // Umbau: Kamera auf das Teil — sichtbare Knoten des Rad-Modells (SQ_V_* je Variante)
    const box = partBox(root, focus);
    if (box) {
      const c = box.getCenter(new THREE.Vector3());
      const s = box.getSize(new THREE.Vector3());
      const pad = focus === "bike_brake" ? 0.1 : 0.06;
      return { center: c, halfH: s.y / 2 + pad, halfW: Math.hypot(s.x, s.z) / 2 + pad };
    }
  }
  if (focus.startsWith("bike")) {
    // Werkstatt: Rad samt Figur, die es hält (nur das Rad schnitte den Kopf ab), etwas Luft
    const box = root ? figureBox(root) : null;
    if (box && !box.isEmpty()) {
      const c = box.getCenter(new THREE.Vector3());
      const s = box.getSize(new THREE.Vector3());
      return { center: c, halfH: s.y / 2 + 0.04, halfW: Math.hypot(s.x, s.z) / 2 };
    }
  }
  switch (focus) {
    case "head":
      return { center: new THREE.Vector3(head.x, head.y + 0.1, head.z), halfH: 0.19, halfW: 0.17 };
    case "torso": {
      const hi = neck.y + 0.08;
      const lo = pelvis.y - 0.12;
      return { center: new THREE.Vector3(0, (hi + lo) / 2, neck.z), halfH: (hi - lo) / 2, halfW: shoulder + 0.14 };
    }
    case "legs":
      return { center: new THREE.Vector3(0, (pelvis.y + 0.08) / 2, pelvis.z), halfH: (pelvis.y + 0.08) / 2 + 0.03, halfW: 0.26 };
    case "feet": {
      const mid = footL.clone().add(footR).multiplyScalar(0.5);
      // Zehen zeigen zur Kamera (+Z): Ausschnitt etwas nach vorn, knapp über dem Boden
      return { center: new THREE.Vector3(mid.x, 0.1, mid.z + 0.06), halfH: 0.14, halfW: Math.abs(footL.x - footR.x) / 2 + 0.14 };
    }
    default:
      return { center: new THREE.Vector3(0, top / 2, pelvis.z), halfH: top / 2 + 0.04, halfW: handX + 0.1 };
  }
}

/** Hüllquader der sichtbaren Rad-Teile eines Umbau-Fokus (null, wenn das Modell sie nicht hat). */
function partBox(root: THREE.Object3D | null, focus: EditorFocus): THREE.Box3 | null {
  if (!root) return null;
  const visible = (o: THREE.Object3D) => {
    for (let p: THREE.Object3D | null = o; p; p = p.parent) if (!p.visible) return false;
    return true;
  };
  const box = new THREE.Box3();
  const add = (o: THREE.Object3D | undefined) => {
    if (o && visible(o)) box.expandByObject(o);
  };
  root.updateMatrixWorld(true);
  root.traverse((o) => {
    const n = o.name;
    if (focus === "bike_cockpit" && (n.startsWith("SQ_V_bar_") || n === "SQ_Anchor_Saddle")) add(o);
    if (focus === "bike_wheel" && n === "SQ_Wheel_F") add(o);
    if (focus === "bike_brake" && (n === "SQ_V_brake_disc_rotorF" || n === "SQ_V_brake_disc_F" || n === "SQ_V_brake_rim_F")) add(o);
  });
  if (focus === "bike_cockpit") {
    // Sattel: Anker ist ein leerer Punkt → etwas Raum um ihn
    const saddle = root.getObjectByName("SQ_Anchor_Saddle");
    if (saddle) box.expandByPoint(saddle.getWorldPosition(new THREE.Vector3()).add(new THREE.Vector3(0, 0.06, 0)));
  }
  return box.isEmpty() ? null : box;
}

/** Abstand, bei dem der Ausschnitt bei diesem Seitenverhältnis ganz ins Bild passt. */
function fitGoal(r: Region, fovDeg: number, aspect: number): Goal {
  const vHalf = THREE.MathUtils.degToRad(fovDeg / 2);
  const hHalf = Math.atan(Math.tan(vHalf) * aspect);
  const dist = Math.max(r.halfH / Math.tan(vHalf), r.halfW / Math.tan(hHalf)) * 1.08 + 0.12;
  return { target: r.center, dist };
}

// Karte: Kamera aus der Blickrichtung der Ansicht so weit zurücksetzen, dass Figur UND Rad
// komplett ins kleine Marker-Bild passen (Hüllkugel) — unabhängig von Körperbau, Helm, Figur.
function FitCamera({ object, from, to }: { object: THREE.Object3D | null; from: [number, number, number]; to: [number, number, number] }) {
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;
  const size = useThree((s) => s.size);
  const invalidate = useThree((s) => s.invalidate);
  useLayoutEffect(() => {
    if (!object || size.width === 0 || size.height === 0) return;
    const box = figureBox(object); // ohne Boden/Schattenfänger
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

// Editor: mit dem Finger drehen; gezeichnet wird nur bei Bewegung (frameloop demand).
// Wechselt das Ziel (Kategorie im Editor), fährt die Kamera in ~0,45 s weich hin und
// behält dabei den Blickwinkel, den man sich gerade gedreht hat.
function Orbit({ root, focus }: { root: THREE.Object3D | null; focus: EditorFocus }) {
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;
  const dom = useThree((s) => s.gl.domElement);
  const invalidate = useThree((s) => s.invalidate);
  const size = useThree((s) => s.size);
  const ctl = useRef<OrbitControls | null>(null);
  const aspect = size.height > 0 ? size.width / size.height : 1;
  const goal = useMemo(() => fitGoal(focusRegion(root, focus), camera.fov, aspect), [root, focus, camera.fov, aspect]);
  useEffect(() => {
    const controls = new OrbitControls(camera, dom);
    controls.target.copy(goal.target);
    controls.enablePan = false;
    controls.minDistance = 0.4;
    controls.maxDistance = 6;
    controls.maxPolarAngle = Math.PI * 0.55;
    controls.update();
    ctl.current = controls;
    const redraw = () => invalidate();
    controls.addEventListener("change", redraw);
    invalidate();
    return () => {
      controls.removeEventListener("change", redraw);
      controls.dispose();
      ctl.current = null;
    };
    // goal nur als Startwert — Wechsel animiert der Effekt darunter
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [camera, dom, invalidate]);

  const goalKey = `${goal.target.toArray().map((v) => v.toFixed(3)).join(",")}|${goal.dist.toFixed(3)}`;
  useEffect(() => {
    const c = ctl.current;
    if (!c) return;
    const fromT = c.target.clone();
    const dir = camera.position.clone().sub(c.target);
    const fromD = dir.length();
    dir.normalize();
    const t0 = performance.now();
    let raf = 0;
    const step = (now: number) => {
      const k = Math.min(1, (now - t0) / 450);
      const e = 1 - (1 - k) ** 3;
      c.target.lerpVectors(fromT, goal.target, e);
      camera.position.copy(c.target).addScaledVector(dir, fromD + (goal.dist - fromD) * e);
      c.update();
      invalidate();
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [goalKey]);
  return null;
}

// Werkstatt-Umbau: kleiner Neon-Laden hinter dem Rad, im Look des Cyberpunk-Titelbilds
// (dunkle Wand, Neonröhren Cyan/Magenta, glänzender Boden). Bewusst billig: ein paar
// Grundkörper + zwei Punktlichter, die das Rad farbig anstrahlen — keine Texturen.
function NeonShop() {
  const scene = useMemo(() => {
    const g = new THREE.Group();
    g.name = "SQ_NeonShop";
    const wall = new THREE.Mesh(
      new THREE.PlaneGeometry(12, 5),
      new THREE.MeshStandardMaterial({ color: "#0b0e18", roughness: 0.85, metalness: 0 }),
    );
    wall.position.set(0, 2.4, -1.6);
    const floor = new THREE.Mesh(
      new THREE.CircleGeometry(7, 48),
      new THREE.MeshStandardMaterial({ color: "#0a0d16", roughness: 0.32, metalness: 0.35 }),
    );
    floor.rotation.x = -Math.PI / 2;
    floor.position.set(0, -0.004, 0);
    floor.receiveShadow = true;
    g.add(wall, floor);
    const tube = (color: string, from: [number, number, number], to: [number, number, number]) => {
      const a = new THREE.Vector3(...from);
      const b = new THREE.Vector3(...to);
      const len = a.distanceTo(b);
      const m = new THREE.Mesh(
        new THREE.CylinderGeometry(0.022, 0.022, len, 12),
        new THREE.MeshStandardMaterial({ color: "#000", emissive: color, emissiveIntensity: 3.2 }),
      );
      m.position.copy(a).add(b).multiplyScalar(0.5);
      m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), b.clone().sub(a).normalize());
      g.add(m);
    };
    tube("#34d9ff", [-1.25, 0.15, -1.55], [-1.25, 2.0, -1.55]);
    tube("#34d9ff", [-1.25, 2.0, -1.55], [0.3, 2.0, -1.55]);
    tube("#ff3ea5", [1.3, 0.35, -1.55], [1.3, 1.9, -1.55]);
    tube("#b16bff", [0.2, 0.02, -1.5], [1.9, 0.02, -1.5]);
    const cyan = new THREE.PointLight("#34d9ff", 6, 6, 1.6);
    cyan.position.set(-1.6, 1.6, -0.9);
    const magenta = new THREE.PointLight("#ff3ea5", 5, 6, 1.6);
    magenta.position.set(1.7, 1.2, -0.9);
    g.add(cyan, magenta);
    // Rückwand quer zur Start-Blickrichtung der Werkstatt-Kamera (VIEW.workshop), damit man
    // frontal auf die Neonröhren schaut statt schräg an der Wandkante vorbei
    const [vx, , vz] = VIEW.workshop.position;
    g.rotation.y = Math.atan2(vx, vz);
    return g;
  }, []);
  useEffect(
    () => () => {
      scene.traverse((o) => {
        if (o instanceof THREE.Mesh) {
          o.geometry.dispose();
          (o.material as THREE.Material).dispose();
        }
      });
    },
    [scene],
  );
  return <primitive object={scene} />;
}

// Licht + Umgebung + Schatten (lib/gfx3d.ts) — dieselben Lichter wie Karte und Widget.
function Studio({ built, level }: { built: Built | null; level: GfxLevel }) {
  const gl = useThree((s) => s.gl);
  const invalidate = useThree((s) => s.invalidate);
  const lights = useMemo(() => studioLights(), []);
  useEffect(() => {
    lights.setLevel(level);
    built?.setGfx(level, environmentFor(gl, level));
    if (built) lights.fit(built.root);
    invalidate();
  }, [built, level, lights, gl, invalidate]);
  return <primitive object={lights.group} />;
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
  // "map": Name ist historisch — der GPS-Marker auf der Karte rendert längst über
  // AvatarMapLayer.ts (Welt-Raum-Layer), nicht mehr über dieses Canvas. Dieser Variant
  // heißt weiter so, treibt aber nur noch die kleinen Ring-Badges (Spiegel-Kopf,
  // Karten-HUD-Icon unten rechts) — darum frontal statt des alten Schrägblicks von
  // schräg oben (Nutzerwunsch, 02.10.2026: "frontal, nicht schräg").
  map: { position: [0, 1.3, 3] as [number, number, number], fov: 30, target: [0, 0.9, 0] as [number, number, number] },
  // Werkstatt-Umbau: schräg von vorn auf das Rad, das die Figur vor sich hält
  workshop: { position: [2.4, 1.1, 2.2] as [number, number, number], fov: 34, target: [0, 0.5, 0.3] as [number, number, number] },
};

export default function Avatar3D({
  look,
  variant = "editor",
  focus = "full",
}: {
  look: AvatarLook | null;
  variant?: "editor" | "map" | "workshop";
  /** Nur Editor: worauf die Kamera fährt (Kategorie). */
  focus?: EditorFocus;
}) {
  const [built, setBuilt] = useState<Built | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [level, setLevel] = useGfxLevel();
  const t = useT();
  const current = useRef<Built | null>(null);
  const lookKey = look ? JSON.stringify(look) : "";

  useEffect(() => {
    if (!look) return;
    let alive = true;
    (async () => {
      try {
        // Editor: ohne Rad, locker stehend (das Rad wird künftig im Stall bearbeitet)
        const next = await loadAvatar(look, variant === "editor" ? { bike: false, pose: "editor" } : {});
        if (!alive) return;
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
  const orbit = variant !== "map";
  return (
    <div className={`sq-avatar3d sq-avatar3d-${variant}`} aria-label={variant === "editor" ? "3D-Ansicht deiner Figur" : variant === "workshop" ? "3D-Ansicht deines Rads" : undefined} aria-hidden={variant === "map" ? true : undefined}>
      <Canvas
        frameloop="demand"
        dpr={[1, 1.75]}
        camera={{ position: view.position, fov: view.fov, near: 0.05, far: 50 }}
        shadows={{ type: THREE.PCFShadowMap }}
        gl={{ antialias: true, alpha: true }}
        onCreated={({ gl }) => {
          gl.toneMapping = THREE.NeutralToneMapping;
        }}
        style={{ background: "transparent" }}
      >
        {/* Cyan-Gegenlicht gedämpft (1,4 → 0,7) und Himmelslicht neutraler: auf blondem Haar
            und heller Haut mischte sich das zu Grün (Feedback 06.10.2026). Lichter, Umgebung
            und Schatten gemeinsam mit Karte/Widget in lib/gfx3d.ts. */}
        <Studio built={built} level={level} />
        {orbit ? (
          <Orbit root={built?.root ?? null} focus={variant === "workshop" && !focus.startsWith("bike") ? "bike" : focus} />
        ) : (
          <FitCamera object={built?.root ?? null} from={view.position} to={view.target} />
        )}
        {variant === "workshop" && <NeonShop />}
        {built && <primitive object={built.root} />}
        <Redraw token={built} />
      </Canvas>
      {orbit && built && (
        // Vorher/Nachher im selben Bild, aus derselben Kamera (gilt überall, auch auf der Karte)
        <button
          type="button"
          className="sq-avatar3d-gfx"
          aria-pressed={level === "rich"}
          onClick={() => setLevel(level === "rich" ? "classic" : "rich")}
        >
          {level === "rich" ? t("graphics.toggleRich") : t("graphics.toggleClassic")}
        </button>
      )}
      {!built && !error && <div className="sq-avatar3d-status">3D-Figur lädt…</div>}
      {error && orbit && <div className="sq-avatar3d-status">3D-Figur nicht verfügbar ({error})</div>}
    </div>
  );
}
